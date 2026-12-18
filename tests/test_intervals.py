"""Quantifiers bind to a single scientific quantity, never to independent verbs."""
import pytest
from research_agent.tasks import trusted, resolve
from research_agent.contracts import Error

@pytest.mark.parametrize("predicate",[
    "请按段估计局部收敛阶", "计算每个相邻区间的观测收敛阶", "逐区间给出收敛阶",
    "请逐段计算局部收敛阶", "这三条记录的收敛阶", "求局部收敛阶，加密倍数不一致",
    "estimate the order of convergence interval by interval",
])
def test_interval_is_not_a_new_operation(predicate):
    q="P015 P063 P127 v1 "+predicate
    t=dict(kind="order",version="v1",records=["P015","P063","P127"])
    assert trusted(q)==resolve(q,t)==t
    assert resolve(q,{"kind":"clarify"})=={"kind":"clarify"}
    with pytest.raises(Error,match="TASK_MISMATCH"):
        resolve(q,t|{"records":list(reversed(t["records"]))})

@pytest.mark.parametrize("modifier",[
    "逐段查询实验并估计收敛阶","逐段计算收敛阶并修改记录","不要按段计算收敛阶",
    "逐段汇总收敛阶和方差","四组记录的收敛阶","这2条记录的局部收敛阶",
    "按段估计收敛阶后保存报告","逐段生成研究报告","按组分别计算收敛阶",
    "若收敛阶足够则删除实验","每个区间的收敛阶并解释原因",
])
def test_count_and_scope_must_be_preserved(modifier):
    q="P015 P063 P127 v1 "+modifier
    assert trusted(q)==dict(kind="clarify")
    with pytest.raises(Error,match="TASK_MISMATCH"):
        resolve(q,dict(kind="order",records=["P015","P063","P127"],version="v1"))
