import pytest
import asyncio
import json
from research_agent.runtime import ManualRuntime, Engine
from research_agent.graph import GraphRuntime
from research_agent.science import describe, Library
from research_agent.contracts import digest, Error
from research_agent.gateway import Ledger, parse_request
from research_agent.application import ApplicationService

Q = [
    "查询随机圆形界面 v1 中扰动幅度0.1、gPC阶数5的实验结果",
    "比较 R001 R002 v1 的误差和耗时",
    "比较 R001 R002 v1 误差，不要比较耗时",
    "只查询 R001 v1，不要生成报告",
    "Poisson 食谱怎么做",
    "Poisson 方程的收敛阶是多少",
]


@pytest.mark.parametrize("runner", [ManualRuntime, GraphRuntime])
@pytest.mark.parametrize("i", range(6))
def test_routes(i, runner, tmp_path):
    e = Engine(tmp_path)
    s = asyncio.run(runner(e).run(Q[i]))
    r = s["result"]
    facts = r.get("facts", {})
    rows = e.reg.validate(s, r.get("refs"))
    calls = [(x["intent"]["name"], x["intent"]["args"]) for x in rows]
    print(json.dumps([Q[i], s["task"], calls, r], ensure_ascii=False))
    assert s["executed"] == s["delivered"] == len(rows)
    assert not (tmp_path / "staged").exists()
    if i == 0:
        assert s["task"]["kind"] == "filter" and calls[0][0] == "filter_experiments"
        assert (
            r["status"] == "ABSTAINED" and r["code"] == "NO_MATCH" and r["total"] == 0
        )
    elif i == 1:
        assert [x["value"] for x in facts["metrics"]] == ["25.00000000", "0.79939212"]
        assert [x[1]["metric"] for x in calls if x[0] == "compare_metrics"] == [
            "relative_l2",
            "runtime_seconds",
        ]
    elif i == 2:
        assert facts["value"] == "25.00000000" and all(
            a.get("metric") != "runtime_seconds" for k, a in calls
        )
    elif i == 3:
        assert facts["record_id"] == "R001" and len(calls) == 1
    elif i == 4:
        assert r["status"] == "ABSTAINED" and not facts
    else:
        assert r["status"] == "ANSWERED" and all(
            x in facts["extract"] for x in ["光滑", "五点", "二阶"]
        )


def test_definition(tmp_path):
    db = Library(tmp_path / "lib")
    a, b = [db.get("R001", "v1") for _ in range(2)]
    b.update(seed=102, record_id="R003")
    b["relative_l2"]["aggregation"] = "across observations"
    del b["record_digest"]
    b["record_digest"] = digest(b)
    with pytest.raises(Error, match="MIXED_GROUP"):
        print(describe([a, b], "relative_l2"))


def test_unknown(tmp_path):
    db = tmp_path / "l"
    x = parse_request("实验")
    Ledger(db).reserve("one", "0", "B2", 0, x)
    with pytest.raises(Error, match="UNKNOWN"):
        Ledger(db).reserve("two", "0", "B2", 0, x)
        print(Ledger(db).summary())
    assert Ledger(db).summary()["attempts"] == 1


def test_report(tmp_path):
    a = ApplicationService(tmp_path)
    r = a.start("Poisson P015 P031 v1 研究报告")
    a.approve(r["run"], r["approval_id"])
    s = (tmp_path / "exports" / a.export(r["run"], "html")["file"]).read_text(
        encoding="utf8"
    )
    assert "<table" in s and "<svg" in s and "<pre>" not in s
