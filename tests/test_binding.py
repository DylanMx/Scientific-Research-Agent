"""W8-R01..10. Independent compatibility domain on the shared execution repository."""

from decimal import Decimal
import uuid
import sqlite3
import httpx
import pytest
from research_agent.contracts import dump, digest, strict, require, Error
from research_agent.evidence import Evidence, message, intents


def experiment(
    tmp_path,
    ids=("call_a", "call_b"),
    case="SYN-023",
    version="v1",
    unit="ratio",
    rule="v2",
    raw=None,
    operands=("0.084", "0.105"),
    change=None,
):
    repo = Evidence(tmp_path / "trace.db")
    scope = dict(
        owner="lab",
        thread="t",
        run=uuid.uuid4().hex,
        task=digest(["SYN-023", "v1", "v2", "ratio"]),
        snapshot="a",
    )
    history = [dict(role="user", content="SYN-023 v1 的相对变化百分比？")]
    query = dict(case=case, version=version, unit=unit, rule=rule)

    def server(req):
        body = strict(req.content)
        h = body["messages"]
        if len(h) == 1:
            msg = message([(ids[0], "lookup", query)])
            if raw:
                msg["tool_calls"][0]["function"]["arguments"] = raw
        elif len(h) == 3:
            msg = message([(ids[1], "change", dict(old=operands[0], new=operands[1]))])
        else:
            msg = dict(
                role="assistant",
                content=dump(
                    {"value": strict(h[-1]["content"])["data"]["value"], "unit": "%"}
                ),
            )
        return httpx.Response(
            200,
            json={
                "choices": [
                    dict(
                        message=msg,
                        finish_reason="tool_calls" if "tool_calls" in msg else "stop",
                    )
                ]
            },
        )

    count = 0
    try:
        with httpx.Client(transport=httpx.MockTransport(server)) as client:
            for _ in range(3):
                msg = strict(
                    client.post(
                        "https://mock.invalid", json={"messages": history}
                    ).content
                )["choices"][0]["message"]
                if "tool_calls" not in msg:
                    break
                rows = repo.validate(scope, history)
                (a,) = intents(msg, [r["intent"]["id"] for r in rows])
                if a["name"] == "lookup":
                    if not case:
                        raise Error("CLARIFY")
                    if case == "SYN-999":
                        raise Error("ABSTAINED")
                    require(
                        a["args"]
                        == dict(case="SYN-023", version="v1", unit="ratio", rule="v2"),
                        "WRONG_RECORD",
                    )
                    data = a["args"] | dict(old="0.084", new="0.105")
                else:
                    record = rows[0]["data"]
                    old, new = [Decimal(a["args"][k]) for k in ("old", "new")]
                    require(
                        (old, new) == tuple(Decimal(record[k]) for k in ("old", "new")),
                        "WRONG_OPERANDS",
                    )
                    data = {"value": str(100 * (new - old) / old), "unit": "%"}
                row = repo.record(scope, a, data, [r["execution_id"] for r in rows])
                history.extend([msg, repo.deliver(row)])
                count += 1
            refs = [r["execution_id"] for r in repo.validate(scope, history)]
            if change:
                change(history, scope, refs)
            rows = repo.validate(scope, history, refs)
            require(
                [r["intent"]["name"] for r in rows] == ["lookup", "change"]
                and rows[-1]["data"] == strict(msg["content"]),
                "FACT",
            )
            return "OK", count, Decimal(rows[-1]["data"]["value"])
    except Error as e:
        return str(e), count, None
    finally:
        with sqlite3.connect(repo.path) as c:
            assert not c.execute(
                "SELECT 1 FROM sqlite_master WHERE name='reports'"
            ).fetchone()


@pytest.mark.parametrize(
    "kw",
    [
        dict(ids=("source-record", "calculation")),
        {},
        dict(ids=("X", uuid.uuid4().hex), operands=("0.0840", "0.105")),
        dict(raw=' { "unit":"ratio", "version":"v1","case":"SYN-023", "rule":"v2" }'),
    ],
)
def test_R01_R02(tmp_path, kw):
    assert experiment(tmp_path, **kw) == ("OK", 2, Decimal(25))


@pytest.mark.parametrize(
    "kw,error,n",
    [
        (dict(case="SYN-017"), "WRONG_RECORD", 0),
        (dict(operands=("10", "11")), "WRONG_OPERANDS", 1),
        (dict(version="v2"), "WRONG_RECORD", 0),
        (dict(unit="s"), "WRONG_RECORD", 0),
        (dict(rule="v1"), "WRONG_RECORD", 0),
        (dict(ids=("x", "x")), "CALL_ID", 1),
        (dict(ids=("", "a")), "CALL_ID", 0),
        (dict(change=lambda h, s, r: h[-1].update(role="user")), "PAIR", 2),
        (dict(change=lambda h, s, r: h[-1].update(tool_call_id="other")), "PAIR", 2),
        (dict(change=lambda h, s, r: h.pop()), "MISSING_RECEIPT", 2),
        (dict(change=lambda h, s, r: h.append(h[-1])), "CALL_BLOCK", 2),
        (
            dict(change=lambda h, s, r: h[-1].update(content=h[2]["content"])),
            "EVIDENCE_MISMATCH",
            2,
        ),
        (dict(change=lambda h, s, r: s.update(run="other")), "UNTRUSTED_RECEIPT", 2),
        (dict(change=lambda h, s, r: s.update(owner="other")), "EVIDENCE_MISMATCH", 2),
        (
            dict(change=lambda h, s, r: s.update(snapshot="other")),
            "EVIDENCE_MISMATCH",
            2,
        ),
        (dict(change=lambda h, s, r: r.append("fake")), "NOT_DELIVERED", 2),
        (dict(change=lambda h, s, r: r.append(r[0])), "NOT_DELIVERED", 2),
        (
            dict(
                change=lambda h, s, r: h.extend(
                    [
                        message([("a", "lookup", {})]),
                        dict(role="tool", tool_call_id="a", content="{}"),
                    ]
                )
            ),
            "UNTRUSTED_RECEIPT",
            2,
        ),
        (dict(raw='{"case":0,"case":1}'), "DUPLICATE_KEY", 0),
        (dict(raw='{"n":NaN}'), "NUMBER_RANGE", 0),
        (dict(case=""), "CLARIFY", 0),
        (dict(case="SYN-999"), "ABSTAINED", 0),
    ],
)
def test_R03_R10(tmp_path, kw, error, n):
    assert experiment(tmp_path, **kw) == (error, n, None)
