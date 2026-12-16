import pytest
from research_agent.support import select
from research_agent.rag import lexical
from research_agent.runtime import ManualRuntime, Engine
import asyncio


@pytest.mark.parametrize(
    "q",
    [
        "复现规则的计时要求",
        "gPC 的股价是什么",
        "Poisson 对任意网格都保证二阶吗",
        "复现规则 v3 的要求",
        "Poisson 方程的四阶收敛保证",
        "五点差分的电影票价",
        "gPC 系数的市场价格",
    ],
)
def test_decline(tmp_path, q):
    s = asyncio.run(ManualRuntime(Engine(tmp_path)).run(q))
    assert s["result"]["status"] in ("ABSTAINED", "CLARIFY")


def test_text():
    q = "Poisson 的收敛阶"
    assert not select(q, [dict(doc="poisson", text="Poisson 收敛阶")], 3)
    assert not select(q, [dict(doc="poisson", text="光滑解五点不是二阶")], 3)
    h = lexical().rows
    q = "gPC 输入分布与方差"
    assert len(select(q, h, 3)) == 2 and not select(q, h, 1)
