import asyncio
import sqlite3
import copy
import json
import math
import pytest
import httpx
from research_agent.application import ApplicationService
from research_agent.contracts import Error, digest, dump, strict
from research_agent.gateway import Ledger, Gateway, parse_request, MODEL
from research_agent.tasks import resolve, scripted
from research_agent.runtime import Engine, ManualRuntime
from research_agent.graph import GraphRuntime
from research_agent.evidence import message
from research_agent.science import Library, order, compare, describe
from research_agent.reporting import render


@pytest.mark.parametrize("runner", [ManualRuntime, GraphRuntime])
@pytest.mark.parametrize("wide", [True, False])
def test_real_pages(tmp_path, runner, wide):
    q = "完整查询 C00 v1 的实验"
    task = dict(kind="filter", filters={"case": "C00"}, version="v1", complete=True)
    log = []

    def respond(req):
        h = strict(req.content)["messages"]
        log.append(h)
        if len(log) == 1:
            m = dict(role="assistant", content=dump(task))
        else:
            done = [strict(x["content"]) for x in h if x["role"] == "tool"]
            if not done or done[-1]["data"]["truncated"]:
                args = dict(
                    filters={"case": "C00"},
                    version="v1",
                    limit=8 if wide else 4,
                    offset=4 * len(done),
                )
                m = message([("dyn." + str(len(done)), "filter_experiments", args)])
            else:
                m = dict(
                    role="assistant",
                    content=dump(
                        dict(
                            status="answer",
                            refs=[x["execution_id"] for x in done],
                            citation=None,
                        )
                    ),
                )
        return httpx.Response(
            200,
            json=dict(
                id="mock",
                model=MODEL,
                choices=[
                    dict(
                        message=m,
                        finish_reason="stop"
                        if "content" in m and not m.get("tool_calls")
                        else "tool_calls",
                    )
                ],
            ),
        )

    e = Engine(
        tmp_path, backend=Gateway("MOCK_HTTP", transport=httpx.MockTransport(respond))
    )
    s = asyncio.run(runner(e).run(q))
    assert s["result"]["status"] == "ANSWERED", s["result"]
    assert s["executed"] == s["delivered"] == (1 if wide else 2)
    assert s["result"]["records"] == ["R00" + str(i) for i in range(1, 7)]
    assert not (tmp_path / "staged").exists()


@pytest.mark.parametrize(
    "question",
    [
        "查询圆形实验",
        "查询圆形 v1 幅度约0.1",
        "查询 v1 幅度0.1或0.2",
        "查询 C02 v1 v2",
        "比较 R001 R002 v1 毫秒",
        "比较 R001 R002 v1 耗时，不要耗时",
        "查询 seed=1e30 v1",
        "查询 case=C02 seed=-7 v1",
        "查询 R001 R002 v3",
        "不要查询 R001 v1",
    ],
)
def test_ambiguous(question):
    assert scripted(question) == {"kind": "clarify"}


def test_candidate():
    q = "filter v1 circle degree=1 amplitude=0.02 seed=101"
    t = scripted(q)
    for patch in (
        dict(degree=2),
        dict(seed=102),
        dict(amplitude=0.01),
        dict(method="FD5"),
    ):
        with pytest.raises(Error):
            resolve(q, t | dict(filters=t["filters"] | patch))
    assert (
        scripted("compare R001 R002 v1 error without runtime")["metric"]
        == "relative_l2"
    )
    with pytest.raises(Error):
        resolve(
            "比较 R001 R002 v1 误差和时间",
            dict(
                kind="compare",
                records=["R001", "R002"],
                version="v1",
                metric="runtime_seconds",
            ),
        )


def test_partial(tmp_path):
    a = ApplicationService(tmp_path)
    r = a.start("比较 R029 R030 v1 误差和用时")
    x, y = r["output"]["facts"]["metrics"]
    assert x["comparable"] and not y["comparable"] and "hardware_id" in y["reasons"]
    assert a.replay(r["run"])["effects"] == 0
    p = a.start("查询 v1 圆形实验")["output"]["facts"]
    assert len(p["records"]) == 4 < p["total"] and p["truncated"]
    q = a.start("完整查询 v1 圆形实验")
    assert q["output"]["code"] == "REFINE_FILTER" and a.replay(q["run"])["effects"] == 0


def test_numeric(tmp_path):
    lib = Library(tmp_path / "d")

    def mod(r):
        del r["record_digest"]
        r["record_digest"] = digest(r)
        return r

    a, b = [lib.get(i, "v1") for i in ("P015", "P031")]
    for key in ("definition", "aggregation", "unit"):
        c = copy.deepcopy(b)
        c["relative_l2"][key] = "s"
        with pytest.raises(ValueError):
            order([a, mod(c)])
    for key in ("protocol_id", "method_version", "seed"):
        with pytest.raises(ValueError):
            order([a, mod(b | {key: 1 if key == "seed" else "x"})])
    with pytest.raises(ValueError):
        order([a, a])
    for field in ("h", "value"):
        c = copy.deepcopy(b)
        c["parameters" if field == "h" else "relative_l2"][field] = 0
        with pytest.raises(Error):
            order([a, mod(c)])
    assert math.isclose(order([a, b])["orders"][0], 2.002087242820401)
    a, b = [lib.get(i, "v1") for i in ("R001", "R002")]
    a["relative_l2"]["value"] = 1e-300
    assert compare(mod(a), b, "relative_l2")["reasons"] == ["NUMERIC_RANGE"]
    c = lib.get("R003", "v1")
    c["relative_l2"]["value"] = 0
    x = describe([mod(c), mod(a | dict(status="failed"))], "relative_l2")
    assert x["n"] == x["missing_count"] == 1 and x["mean"] == 0


def test_receipts(tmp_path):
    a = ApplicationService(tmp_path)
    q = "比较 R029 R030 v1 的误差和耗时，生成报告"
    s = a.start(q)
    assert s["status"] == "PENDING_APPROVAL", s
    r = s["run"]
    with pytest.raises(Error):
        a.export(r, "html")
    x = a.approve(r, s["approval_id"])
    assert x == a.approve(r, s["approval_id"])
    for fmt in ("html", "md", "json"):
        f = tmp_path / "exports" / a.export(r, fmt)["file"]
        txt = f.read_text(encoding="utf8")
        if fmt == "json":
            assert json.loads(txt) == a.report(r)
        else:
            assert "SYNTHETIC" in txt and "不可比" in txt and "<svg" in txt
        f.write_bytes(b"other")
        with pytest.raises(Error, match="EXPORT_CONFLICT"):
            a.export(r, fmt)
        assert f.read_bytes() == b"other"
    obj = a.report(r)
    obj["facts"]["table"][0]["case_id"] = "<script>alert(1)</script>"
    assert "<script>" not in render(obj, "html")
    assert a.replay(r)["effects"] == 1
    for action in ("cancel", "reject", "expire"):
        s = a.start(q)
        r = s["run"]
        if action == "expire":
            ApplicationService(tmp_path, clock=lambda: s["expires"] + 1).approve(
                r, s["approval_id"]
            )
        elif action == "cancel":
            a.cancel(r)
        else:
            a.reject(r, s["approval_id"])
        with pytest.raises(Error):
            a.export(r)
        assert a.replay(r)["effects"] == 0


def test_paid_lock(tmp_path):
    path = tmp_path / "mock"
    a = Ledger(path)
    rid = a.reserve("one", "0", "B3", 1, parse_request("test"))
    b = Ledger(path)
    assert a.pending() == "IN_FLIGHT" and b.pending() == "UNCONFIRMED"
    with pytest.raises(Error):
        b.settle(rid, {})
    with pytest.raises(Error):
        Gateway("LIVE", ledger=a)
    assert a.summary() == b.summary() and a.summary()["attempts"] == 1
    with sqlite3.connect(path) as c:
        assert c.execute("select status from charges").fetchone()[0] == "POSSIBLY_SENT"
    a.unknown(rid)
    assert b.summary()["reserve"] > 0
