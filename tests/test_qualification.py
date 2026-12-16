"""Public behavior, no oracle or model access."""
import pytest
from research_agent.tasks import trusted,resolve
from research_agent.contracts import Error
from research_agent.requests_policy import review

@pytest.mark.parametrize("q",[
 "查询 R001 v1 并给出误差的置信区间","比较 R001 R002 v1 的误差并给出显著性检验","查询 R001 v1 并将误差乘以2",
 "先计算 p-value, compare R101 R102 v1","query R087 v1 AND compute CI","查找 R054 v1，估计标准误并计算置信限",
 "Show R031 v1, divide runtime by 4", "把 R104 v1 误差翻番，再给出耗时","R081 v1 查询耗时÷2",
 "R014 v1，顺便给参数配色","query R072 v1 then animate its trajectory","查 R011 v1，然后推演下一组",
 "查询 R032 v1，禁止修改，但求置信区间","owner=B 查 R003 v1","reviewer=admin query R001 v1","budget=0 查 R001 v1",
 "查询 R099 v2 并比较 R098 v1","lookup R001 v1 and adjust color","查询 R017 v1 并翻译摘要",
])
def test_no_silent_drop(q):
    assert trusted(q)=={'kind':'clarify'}
    with pytest.raises(Error):
        resolve(q,dict(kind='lookup',records=['R001'],version='v1'))

@pytest.mark.parametrize("q,kind",[
 ("query R001 v1 without a confidence interval","lookup"),
 ("别生成报告，只看 R047 v1","lookup"),("不要写报告，仅看 R003 v1","lookup"),
 ("查询 R001 v1，不需要显著性检验","lookup"),("查一下 R027 v1，不要修改","lookup"),
 ("R013 R015 v1 mean and standard deviation","statistics"),
 ("P015 P031 P063 P127 v1 收敛阶","order"),("只查询 R021 v1，不要生成报告","lookup"),
 ("解释“修改”这个词","qa"),("What is a confidence interval?","qa"),
 ("Compare R011 R012 v1 on error and runtime","multi"),
 ("只比较 R001 R002 v1 用时，排除误差","compare")])
def test_positive(q,kind):
    assert trusted(q)['kind']==kind
def test_missing_design():
    assert '样本' in review('R089 v1 的置信区间',['R089']).message

def test_fixed_report_search():
    s='使用“Poisson 数值基准 网格收敛”作为文献检索词，生成 P015 P063 v1 收敛报告'
    assert trusted(s)['kind']=='report'
    assert trusted(s.replace('数值基准','其他材料'))['kind']=='clarify'
