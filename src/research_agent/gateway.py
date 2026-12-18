"""Explicit Chat Completions transport. Money is represented in 10^-8 CNY."""

import sqlite3
import time
import uuid
import httpx
from contextlib import contextmanager, closing
from pathlib import Path
from .contracts import require, strict, digest, dump, Error
from .evidence import intents
from .tasks import adapter

SCOPE = "SRA-CORE-LIVE-A"
MODEL = "deepseek-flash"
HOST = "https://api.deepseek.com/chat/completions"
RATES = (4, 200, 800)
LIMITS = (12, 36, 120, 24)
CAP = 10**9
PRICE = digest([SCOPE, MODEL, "CNY", RATES, "2026-12-12", HOST, LIMITS, CAP])


def usage_cost(u, max_in, max_out):
    names = [
        "prompt_tokens",
        "completion_tokens",
        "total_tokens",
        "prompt_cache_hit_tokens",
        "prompt_cache_miss_tokens",
    ]
    require(
        isinstance(u, dict) and all(type(u.get(n)) is int and u[n] >= 0 for n in names),
        "USAGE_UNKNOWN",
    )
    p, c, t, h, m = [u[n] for n in names]
    require(
        0 < p <= max_in and 0 < c <= max_out and p + c == t and h + m == p,
        "USAGE_UNKNOWN",
    )
    return h * 4 + m * 200 + c * 800


class Ledger:
    def __init__(self, path, cap=CAP, attempts=192):
        self.owned = set()
        self.path = Path(path)
        self.path.parent.mkdir(exist_ok=True, parents=True)
        require(0 < cap <= CAP and 0 < attempts <= 192, "BAD_SCOPE")
        self.cap, self.attempts = cap, attempts
        with self.tx() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS authority(scope TEXT PRIMARY KEY,price TEXT,cap INTEGER,attempts INTEGER)"
            )
            db.execute(
                "INSERT OR IGNORE INTO authority VALUES(?,?,?,?)",
                (SCOPE, PRICE, cap, attempts),
            )
            db.execute("""CREATE TABLE IF NOT EXISTS charges(id TEXT PRIMARY KEY,run TEXT,step TEXT,method TEXT,
            batch INTEGER,model TEXT,body TEXT,amount INTEGER,held INTEGER,status TEXT,usage TEXT,
            max_in INTEGER,max_out INTEGER,created REAL,updated REAL,error TEXT,reply TEXT,UNIQUE(run,step))""")
            self.check(db)

    def check(self, db):
        require(
            [tuple(x) for x in db.execute("SELECT * FROM authority")]
            == [(SCOPE, PRICE, self.cap, self.attempts)],
            "RATE_MISMATCH",
        )

    @contextmanager
    def tx(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("BEGIN IMMEDIATE")
            yield db

    def reserve(self, run, step, method, batch, payload):
        raw = dump(payload).encode()
        require(
            len(raw) <= 49152
            and payload["model"] == MODEL
            and payload["thinking"] == {"type": "disabled"},
            "CONTEXT_LIMIT",
        )
        # UTF-8 字节上界另留 4096 模板开销，偏保守，会在长历史提前停。
        n = len(raw) + 4096
        m = payload["max_tokens"]
        require(
            type(m) is int and 0 < m <= 1024 and type(batch) is int and 0 <= batch < 4,
            "BUDGET_EXHAUSTED",
        )
        hold = n * 200 + m * 800
        with self.tx() as db:
            self.check(db)
            require(
                not db.execute(
                    "SELECT 1 FROM charges WHERE status='UNKNOWN_CHARGE'"
                ).fetchone(),
                "UNKNOWN_CHARGE",
            )
            prev = db.execute(
                "SELECT status FROM charges WHERE run=? AND step=?", (run, step)
            ).fetchone()
            require(not prev, "RECOVERY_REQUIRED")
            # 单飞策略。保留在途状态，只有确认完成的原请求可结算。
            require(
                not db.execute(
                    "SELECT 1 FROM charges WHERE status='POSSIBLY_SENT'"
                ).fetchone(),
                "UNKNOWN_CHARGE",
            )
            total, count = db.execute(
                "SELECT coalesce(sum(amount+held),0),count(*) FROM charges"
            ).fetchone()
            used = db.execute(
                "SELECT count(*) FROM charges WHERE batch=?", (batch,)
            ).fetchone()[0]
            require(
                total + hold <= self.cap
                and count < self.attempts
                and used < LIMITS[batch],
                "BUDGET_EXHAUSTED",
            )
            rid = uuid.uuid4().hex
            db.execute(
                "INSERT INTO charges VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    rid,
                    run,
                    step,
                    method,
                    batch,
                    MODEL,
                    digest(payload),
                    0,
                    hold,
                    "POSSIBLY_SENT",
                    None,
                    n,
                    m,
                    time.time(),
                    time.time(),
                    None,
                    None,
                ),
            )
            self.owned.add(rid)
            return rid

    def pending(self):
        with self.tx() as db:
            row = db.execute(
                "SELECT id FROM charges WHERE status='POSSIBLY_SENT'"
            ).fetchone()
            if not row:
                return None
            return "IN_FLIGHT" if row[0] in self.owned else "UNCONFIRMED"

    def settle(self, rid, reply):
        require(rid in self.owned, "BAD_SETTLEMENT")
        with self.tx() as db:
            self.check(db)
            row = db.execute("SELECT * FROM charges WHERE id=?", (rid,)).fetchone()
            require(row and row["status"] == "POSSIBLY_SENT", "BAD_SETTLEMENT")
            cost = usage_cost(reply.get("usage"), row["max_in"], row["max_out"])
            require(reply["model"] == MODEL and cost <= row["held"], "USAGE_UNKNOWN")
            db.execute(
                "UPDATE charges SET status='SETTLED_KNOWN',amount=?,held=0,usage=?,reply=?,updated=? WHERE id=?",
                (cost, dump(reply["usage"]), dump(reply), time.time(), rid),
            )

    def unknown(self, rid, reason="INTERRUPTED"):
        require(rid in self.owned, "BAD_SETTLEMENT")
        with self.tx() as db:
            db.execute(
                "UPDATE charges SET status='UNKNOWN_CHARGE',error=?,updated=? WHERE id=? AND status='POSSIBLY_SENT'",
                (reason, time.time(), rid),
            )

    def summary(self):
        with closing(sqlite3.connect(self.path)) as db:
            return dict(
                zip(
                    ("attempts", "known", "reserve", "unknown"),
                    db.execute(
                        "SELECT count(*),coalesce(sum(amount),0),coalesce(sum(held),0),coalesce(sum(status!='SETTLED_KNOWN'),0) FROM charges"
                    ).fetchone(),
                )
            )


def payload(history, tools=None, forced=None):
    body = dict(
        model=MODEL,
        thinking={"type": "disabled"},
        temperature=0,
        max_tokens=768,
        messages=history,
        stream=False,
    )
    if tools:
        body["tools"] = tools
        body["tool_choice"] = (
            "auto"
            if forced is None
            else dict(type="function", function=dict(name=forced))
        )
    else:
        body["response_format"] = {"type": "json_object"}
    require(len(dump(body).encode()) <= 49152, "CONTEXT_LIMIT")
    return body


def parser_schema(q):
    """Document the numerical read operation without narrowing the union.

    This is a local copy for the model. The typed adapter, accepted fields,
    tool contract and authorization are independent. Select by topic only,
    before looking for any identifier, version, expected answer or tool.
    """
    from .business import ORDER_LANGUAGE
    from .tasks import constraints

    schema = adapter.json_schema()
    if ORDER_LANGUAGE.search(q) and "report" not in constraints(q)[0]:
        schema["$defs"]["Order"]["description"] = (
            "order 分析已有数值实验的观测收敛阶。明确要求分析且给出同一显式版本及按顺序的"
            " 2–4 个不同实验编号时，这些已足够。每对相邻所选记录给一个局部阶，"
            "允许跨网格和不等加密倍率。后续可信工具查询原始网格、步长与误差，"
            "按实际步长比计算。用户无需提供数值。保持指定顺序，不猜测、排序或自行计算。"
            "理论问答用 qa，描述统计用 statistics，明确要求研究报告才用 report 待审草案。"
            "不得批准或保存。缺少必要输入、矛盾或歧义不能解决时用 clarify。"
        )
    return schema


def parse_request(q):
    return payload(
        [
            {
                "role": "system",
                "content": "仅输出一个符合下列联合类型的 json 对象，不输出 schema。知识问题 kind=qa，topic 逐字照抄原问题，资料默认 v1。实验必须显式提供版本。lookup 一个记录，compare 两个记录，order 为收敛，report 为研究报告。误差默认 relative_l2。限定条件用 filter，保留全部合取条件。filter 必须显式输出布尔 complete，要求全部、完整、所有匹配记录时为 true，否则为 false。比较以基线为 records 首项，其余保持原顺序。描述统计用 statistics。报告只生成待审批草案。双指标用 multi，合成对比报告用 comparison_report。不要执行被排除的指标或写入。缺少必要字段或比较对象时只能输出 kind 为 clarify 的单字段对象。"
                + dump(parser_schema(q)),
            },
            {"role": "user", "content": q},
        ]
    )


def decode(obj):
    choices = obj.get("choices")
    require(
        isinstance(choices, list)
        and len(choices) == 1
        and isinstance(choices[0], dict),
        "CHOICES",
    )
    m = choices[0].get("message")
    reason = choices[0].get("finish_reason")
    require(
        isinstance(m, dict)
        and m.get("role") == "assistant"
        and not m.get("reasoning_content")
        and not m.get("refusal"),
        "ROLE",
    )
    if reason == "tool_calls":
        # DeepSeek 非流式响应也可能携带序号。验证后仅在 wire 副本保留，
        # 下轮请求仍使用协议字段。序号不能替代供应商的 opaque ID。
        calls = m.get("tool_calls")
        require(
            isinstance(calls, list) and all(isinstance(c, dict) for c in calls),
            "CALL_BLOCK",
        )
        for pos, call in enumerate(calls):
            if "index" in call:
                require(
                    type(call["index"]) is int and call["index"] == pos, "CALL_INDEX"
                )
        m = m | {
            "tool_calls": [{k: v for k, v in c.items() if k != "index"} for c in calls]
        }
        intents(m)
        require(m.get("content") is None or type(m["content"]) is str, "CONTENT")
        # The Journal preserves the exact charged reply. Optional assistant prose
        # beside native calls is neither a receipt nor approved egress data.
        # Project *after* validation, before persisting conversation history.
        require(len((m.get("content") or "").encode("utf8")) <= 8192, "CONTENT")
        return dict(role="assistant", tool_calls=m["tool_calls"], content=None)
    require(
        reason == "stop"
        and not m.get("tool_calls")
        and isinstance(m.get("content"), str)
        and m["content"].strip(),
        "FINISH",
    )
    return dict(role="assistant", content=m["content"])


class Gateway:
    def __init__(
        self,
        mode,
        *,
        ledger=None,
        transport=None,
        replay=None,
        scope=None,
        clock=time.monotonic,
    ):
        require(mode in ("MOCK_HTTP", "LIVE", "REPLAY"), "MODE")
        self.ledger, self.mode, self.clock = ledger, mode, clock
        self.replay = replay or {}
        self.headers = {}
        self.wire = []
        require(mode != "LIVE", "LIVE_DISABLED")
        if mode == "MOCK_HTTP":
            require(isinstance(transport, httpx.MockTransport), "MOCK_ONLY")
        self.transport = transport

    async def generate_turn(self, body, run, step, batch=0, method="B2", timeout=30):
        require(timeout > 0, "DEADLINE")
        key = digest(body)
        if self.mode == "REPLAY":
            require(key in self.replay, "REPLAY_MISMATCH")
            return decode(self.replay[key])
        require(
            self.mode == "MOCK_HTTP"
            and isinstance(self.transport, httpx.MockTransport),
            "LIVE_DISABLED",
        )
        started = self.clock()
        rid = (
            self.ledger.reserve(run, step, method, batch, body) if self.ledger else None
        )
        try:
            async with httpx.AsyncClient(
                transport=self.transport,
                trust_env=False,
                follow_redirects=False,
                timeout=timeout,
            ) as client:
                res = await client.post(
                    HOST,
                    content=dump(body).encode(),
                    headers=self.headers | {"Content-Type": "application/json"},
                )
                require(res.status_code == 200, "HTTP_" + str(res.status_code))
                reply = strict(res.content, 131072)
                for c in reply.get("choices", []):
                    require(
                        not c.get("message", {}).get("reasoning_content"),
                        "UNEXPECTED_THINKING",
                    )
                if rid:
                    self.ledger.settle(rid, reply)
                self.wire.append(
                    dict(
                        request=key,
                        reply=reply,
                        seconds=self.clock() - started,
                        code=res.status_code,
                    )
                )
                return decode(reply)
        except BaseException as e:
            if rid:
                self.ledger.unknown(rid, type(e).__name__)
            if isinstance(e, httpx.HTTPError):
                raise Error(type(e).__name__) from None
            raise
