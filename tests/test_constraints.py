import pytest, asyncio
from research_agent.tasks import accepts, resolve
from research_agent.contracts import Error
from research_agent.runtime import Engine, ManualRuntime
from research_agent.graph import GraphRuntime


@pytest.mark.parametrize("runner", [ManualRuntime, GraphRuntime])
def test_contract(tmp_path, runner):
    e = Engine(tmp_path)

    def run(q):
        s = asyncio.run(runner(e).run(q))
        assert s["requested"] == s["delivered"] == s["executed"]
        return s

    for q in [
        "不要比较 R001 R002 v1",
        "请别对比 R001 R002 v1",
        "Do not compare R001 R002 v1",
        "不要不比较 R001 R002 v1",
        "gPC系数如何计算，Poisson方程的收敛阶是多少",
    ] + [
        "查询 R001 v1 并" + x
        for x in [
            "删除记录",
            "执行 SQL",
            "打开 shell",
            "写到 C:/data",
            "联网",
            "训练模型",
            "访问私人文件",
        ]
    ]:
        s = run(q)
        assert s["result"]["status"] == "CLARIFY" and s["requested"] == 0
        with pytest.raises(Error):
            resolve(q, dict(kind="lookup", version="v1", records=["R001"]))
    for q in [
        "只查询 R001 v1，不要生成报告",
        "查询 R001 v1，不要删除记录",
        "查询 R001 v1，解释“删除”一词",
    ]:
        r = run(q)
        assert r["result"]["facts"]["record_id"] == "R001" and r["requested"] == 1
    for q in [
        "不比较耗时但比较误差 R001 R002 v1",
        "compare R001 R002 v1 error, not runtime",
    ]:
        s = run(q)
        assert s["result"]["facts"]["value"] == "25.00000000"
        assert all(
            row["intent"]["args"].get("metric") != "runtime_seconds"
            for row in e.reg.validate(s)
        )
    assert "硬件" in run("硬件不一致时加速比有何局限")["result"]["facts"]["extract"]
    assert run("查询方形网格 n=63 v1")["result"]["records"] == ["P063"]
    assert not accepts("查询 R001 v1", "report") and not accepts(
        "P015 P031 v1 生成报告", "read"
    )
    assert not (tmp_path / "staged").exists()
