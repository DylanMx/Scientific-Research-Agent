"""The numerical read contract must never bypass model abstention or draft consent."""
import pytest
from research_agent.gateway import parser_schema,parse_request
from research_agent.tasks import trusted,resolve,adapter

@pytest.mark.parametrize("q",[
    "Estimate observed orders of convergence for P015 P063 in v1.",
    "v1 P015 P031 按实际步长比求局部收敛阶",
    "求 v1 的 P015 P031 P127 收敛阶，不要生成报告",
])
def test_order_documentation_is_not_a_decision(q):
    typed=adapter.json_schema()
    documented=parser_schema(q)
    doc=documented["$defs"]["Order"].pop("description")
    assert all(x in doc for x in ("步长","误差","工具","顺序","clarify"))
    assert typed==documented==adapter.json_schema()
    assert trusted(q)["kind"]=="order"
    assert resolve(q,{"kind":"clarify"})=={"kind":"clarify"}
    assert "tools" not in parse_request(q)

@pytest.mark.parametrize("q",[
    "计算 v1 P031 收敛阶","P015 P031 收敛阶",
    "v1 P015 v2 P031 收敛阶","v1 P015 P031 生成并保存报告",
    "求 P015 P031 v1 收敛阶并解释原因","P015 P031 v1 局部收敛阶并给出误差中位数",
])
def test_order_out_of_scope(q):
    assert trusted(q)["kind"]=="clarify"

def test_order_not_in_report_or_lookup():
    for q in ("查询 R001 v1", "请用 v1 的 P015 P031 P127 生成收敛研究报告，等待审批。"):
        assert parser_schema(q)==adapter.json_schema()
