"""Developer metamorphic tests, separate from any qualification data."""
import pytest
from research_agent.tasks import trusted, resolve
from research_agent.goals import covered

def test_background_preserves_identity():
    for clause in ('我在复核过往数据的时候，','在检查旧记录时，','核查实验记录时，','复核旧数据，','While checking prior records, '):
        q=clause+'请显示 R083 v2'
        t=dict(kind="lookup",records=["R083"],version="v2")
        assert resolve(q,t)==t
        with pytest.raises(ValueError):
            resolve(q,t|dict(records=['R084']))

@pytest.mark.parametrize("text",[
    '在 v2 中，筛选所有 C02 的记录，种子为 102',
    'v2，列举全部种子 102 的记录，算例 C02',
    'In v2, list all records for case C02 and seed 102',
    '按种子 102 和 C02 筛选 v2，要求完整记录',
    'C02，seed=102，v2，请返回全部记录',
])
def test_primary_scope(text):
    t=dict(kind="filter",filters=dict(case="C02",seed=102),complete=True,version="v2")
    assert resolve(text,t)['complete'] and covered(text,t)
    with pytest.raises(ValueError):
        resolve(text,t|dict(complete=False))

@pytest.mark.parametrize("term",['sample standard deviation','mean and sample standard deviation',
        'mean and population standard deviation', 'sample and population standard deviations',
        'population standard deviation and sample standard deviation'])
def test_statistics_phrases(term):
    q=f'Calculate the {term} of runtime for R031, R033 and R035 in v2'
    assert resolve(q,dict(kind='statistics',version='v2',records=['R031','R033','R035'],metric='runtime_seconds'))['kind']=='statistics'

@pytest.mark.parametrize("q",['检查 R059 和 R071 v2 的运行时间是否可比',
    '核查 v2 中 R059 与 R071 的时间可比吗','请核对 R059、R071 v2 的时间是否可以比较',
    'Check whether runtimes for R059 and R071 are comparable in v2'])
def test_check_as_modality(q):
    t=dict(kind='compare',version='v2',metric='runtime_seconds',records=['R059','R071'])
    assert resolve(q,t)==t

@pytest.mark.parametrize('q',[
    '核查 R021，查询 R022 v1','查询 v1 C04 seed=101 再读 R019','先筛选 C04 v1 再查看 R019',
    '查 R019 v1 并列出 C04 的记录','列举 v1 C04 和查询 R019','列出 C04 v1 的记录，检查 R019',
    '精度对比 R019 R020 v1，同时查看全部记录','筛选 C04 v1，返回所有记录',
    '查找 C04 v1 的记录，同时读取 R019','列出 C04 v1 再查一下 R019',
    '查 C04 v1并显示 R019','列出 C04 v1，R019 另查','列出 C04 v1 的记录和 R019',
    'Find case C04 in v1 then show R019','Read R019 v1 and list records with seed 101',
    'Filter case C04 in v1, also look up R019','check R019 and compare runtime with R020 in v1',
    '查询 R019 并核查 R020 耗时是否可比 v1','核查记录并修改，读 R019 v1',
    '在不要查询时，查看 R019 v1','别检查 R019 v1','检查记录时，别读 R019 v1',
    'Do not check whether R019 and R020 are comparable for runtime in v1',
    'Show R019 in v1 and give all versions','查询 R019 v1 并自动保存',
    'Compare R019 and R020 in v1, calculate sample standard deviation of error',
    'Compute weighted sample standard deviation of error for R019 and R021 v1',
    '查询 v1 R019 并给出全部原始记录','对比 R019 R020 v1，补查 C04',
    '筛选 C04 v1，并查询种子为 101 的记录','筛选 C04 v1 且查找圆形记录',
])
def test_no_silent_conjunction(q):
    assert trusted(q)==dict(kind='clarify')
    with pytest.raises(ValueError):
        resolve(q,dict(kind='filter',filters=dict(case='C04',record='R019'),version='v1',complete=False))

@pytest.mark.parametrize('q',[
    '查 R019 v1，再看 C01 的实验','筛选 C01 v1 并检索 R019',
    '查 R019 v1 计算误差','Read R019 v1 then compute runtime',
    '查询 C04 和 R019 v1','查询 R019 v1，另查它的误差',
    '列出 C01 v1 的记录；看 R019','筛选 C01 v1 并再次核查 R019',
])
def test_other_action_boundaries(q):
    assert trusted(q)=={'kind':'clarify'}
