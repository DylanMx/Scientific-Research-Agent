"""每次工具执行由本地服务写入，最终请求中逐块核验。"""

import json
import sqlite3
import uuid
from contextlib import closing
from .contracts import strict, digest, dump, require


def intents(message, seen=()):
    calls = message.get("tool_calls")
    require(
        message.get("role") == "assistant"
        and isinstance(calls, list)
        and 1 <= len(calls) <= 3,
        "CALL_BLOCK",
    )
    used = set(seen)
    result = []
    for c in calls:
        require(
            isinstance(c, dict)
            and set(c) == {"id", "type", "function"}
            and c["type"] == "function",
            "CALL_SCHEMA",
        )
        cid = c["id"]
        require(
            type(cid) is str
            and cid.isprintable()
            and 0 < len(cid) <= 200
            and cid.strip() == cid
            and cid not in used,
            "CALL_ID",
        )
        used.add(cid)
        f = c["function"]
        require(
            type(f) is dict
            and set(f) == {"name", "arguments"}
            and type(f["name"]) is str
            and type(f["arguments"]) is str,
            "CALL_SCHEMA",
        )
        result.append(dict(id=cid, name=f["name"], args=strict(f["arguments"], 4096)))
    return result


def message(calls):
    return dict(
        role="assistant",
        content=None,
        tool_calls=[
            dict(id=i, type="function", function=dict(name=k, arguments=dump(v)))
            for i, k, v in calls
        ],
    )


class Evidence:
    def __init__(self, path, initialize=True):
        self.path = path
        if initialize:
            with closing(sqlite3.connect(path)) as c:
                c.execute("""CREATE TABLE IF NOT EXISTS evidence_records(
                execution_id TEXT PRIMARY KEY, run TEXT NOT NULL, native TEXT NOT NULL,
                body TEXT NOT NULL, UNIQUE(run,native))""")

    def record(self, scope, intent, data, inputs=(), status="OK"):
        # 父引用只能指向先前经验证的工具结果
        row = dict(
            scope=scope,
            intent=intent,
            data=data,
            inputs=list(inputs),
            status=status,
            execution_id=uuid.uuid4().hex,
            result_hash=digest(data),
            method_version="science/2",
        )
        raw = dump(row)
        require(len(raw.encode()) <= 24576, "RESULT_LIMIT")
        with closing(sqlite3.connect(self.path)) as c, c:
            c.execute(
                "INSERT INTO evidence_records VALUES(?,?,?,?)",
                (row["execution_id"], scope["run"], intent["id"], raw),
            )
        return row

    @staticmethod
    def deliver(r):
        return dict(
            role="tool",
            tool_call_id=r["intent"]["id"],
            content=dump(
                {k: r[k] for k in ("execution_id", "status", "data", "result_hash")}
            ),
        )

    def validate(self, scope, messages, refs=None):
        paired = {}
        seen = set()
        index = 0
        with closing(sqlite3.connect(self.path)) as c:
            while index < len(messages):
                m = messages[index]
                index += 1
                if m.get("role") in ("system", "user") and not seen:
                    continue
                calls = intents(m, seen)
                earlier = set(paired)
                for a in calls:
                    seen.add(a["id"])
                    require(index < len(messages), "MISSING_RECEIPT")
                    tool = messages[index]
                    index += 1
                    require(
                        tool.get("role") == "tool"
                        and tool.get("tool_call_id") == a["id"],
                        "PAIR",
                    )
                    row = c.execute(
                        "SELECT body FROM evidence_records WHERE run=? AND native=?",
                        (scope["run"], a["id"]),
                    ).fetchone()
                    require(row, "UNTRUSTED_RECEIPT")
                    r = json.loads(row[0])
                    ex = r["execution_id"]
                    require(
                        dump(r["intent"]) == dump(a)
                        and r["scope"] == scope
                        and tool == self.deliver(r)
                        and r["result_hash"] == digest(r["data"]),
                        "EVIDENCE_MISMATCH",
                    )
                    require(
                        ex not in paired
                        and set(r["inputs"]) <= earlier
                        and r["method_version"] == "science/2",
                        "LINEAGE",
                    )
                    paired[ex] = r
        if refs is not None:
            require(
                len(set(refs)) == len(refs) and set(refs) == set(paired),
                "NOT_DELIVERED",
            )
        return list(paired.values())
