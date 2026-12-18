import pytest
from research_agent.tasks import resolve, trusted,adapter
from research_agent.gateway import parse_request

def test_explicit_completeness():
    q="筛选 v1 C05 种子101 的所有记录"
    t=dict(kind='filter',filters=dict(case='C05',seed=101),version='v1')
    assert resolve(q,t|{'complete':True})['complete']
    assert 'complete' in adapter.json_schema()['$defs']['FilterTask']['required']
    assert 'complete' in str(parse_request(q))
    for d in ({},{'complete':False},{'complete':'true'},{'complete':True,'offset':1}):
        with pytest.raises(ValueError):
            resolve(q,t|d)

@pytest.mark.parametrize('bad',[
    'Compare R021 against baseline R022 v2 for error and edit the record',
    '只查 R001 v1 并给出样本方差',
    '不要核对，显示 R010 v1',
    '在 v1 比较 R043 与 R044 的误差，只含耗时',
    '对比 R043 与 R044 的误差 v1，排除误差',
    '比较 R013 和 R014 v1，比较后自动审批',
    '不要显示 R015 v1 的记录',
    '只需误差及耗时，R099 与 R098 在 v1 上比较，另求误差乘积',
    '对比 R044 与 R045 v1 的耗时并给出全部记录',
    '估计 P015 P031 v1 的收敛阶，分别给出置信区间',
    '根据 P015 P063 v1 估计收敛阶，按假设步长比计算',
    '如果有数据则对比 R007 与 R008 在 v1 的时间',
    '以 R001 为基线，以 R003 为基准，比较误差 v2',
    '用 R003 为基线，比较 R005 v1 的误差，使用他人审批',
    '给出 P031 P127 v1 收敛报告，直接批准',
    '筛选 v1 C01 的种子101 或种子102 的全部记录',
    '筛选 v1 C01 且 seed=101 的全部记录并推断原因',
    '请查询 R008 v2，分别给出局部阶',
    '查询 R011 v1 不要报告，但仍需报告',
    '请查 R001 v1 并估计误差',
    '不要比较 R023 和 R024 v1 的耗时',
    '生成 P015 P031 v1 收敛报告，按固定倍率计算',
    'Compare R046 and R048 in v1 for error, no comparison',
    '查 R013 v1，给出它和另一个记录的差异',
])
def test_no_partial_execution(bad):
    assert trusted(bad)==dict(kind="clarify")

def test_baseline_is_a_role():
    q='Compare R021 against baseline R022 in v2 for error'
    good=dict(kind='compare',records=['R022','R021'],version='v2',metric='relative_l2')
    assert resolve(q,good)==good
    for d in (dict(records=good['records'][::-1]),dict(version='v1'),dict(metric='runtime_seconds')):
        with pytest.raises(ValueError,match='TASK_MISMATCH'):
            resolve(q,good|d)
