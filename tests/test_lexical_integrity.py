"""Punctuation may neither grant an extra operation nor invalidate a closed request."""
import pytest
from research_agent.tasks import trusted, resolve

@pytest.mark.parametrize("end",["",".","。","?","？","!","！"," . "])
def test_outer_boundary(end):
    for q,k in [
        ('Check whether runtime for R037 and R043 is comparable in v1','compare'),
        ('在复核实验时，调阅 R031 v1，保留原始参数','lookup'),
        ('检查 R067 与 R073 v1 的执行时间是否可比','compare'),
        ('Find all records in v1 for seed 101 and case C05','filter'),
        ('Write a Poisson grid convergence report for P015 and P063 in v1','report'),
        ('求 P031 P063 P127 v1 的收敛阶，分别计算各段局部阶','order'),
    ]:
        t=trusted(q+end)
        assert t['kind']==k
        assert resolve(q+end,t)==t

@pytest.mark.parametrize('q',[
    'Query R031 in v1.2','Query R031 v1.exe','Query R031 v1. Show R042',
    '查询 R031 v1。再获取 C05 的记录','查 R031 v1 再筛选全部 C05 记录。',
    'Do not write a convergence report for P015 P063 v1.',
    'Write a convergence report for P031 P063 v1 and write a file.',
    'Write a report for P031 P063 v1 to disk.',
    'Write a Poisson convergence report for R033 R034 v2.',
    'Write a grid convergence report for P031 P063 v1 and approve it.',
    'Write a report for P015 P063 v1 and email it.',
    '写 P031 P063 v1 收敛报告，别计算局部阶。','请分别删除 R031 和 R032 v1',
    '分别修改 R037 R038 v1 的耗时，比较误差','查询 R001 v1 并分别计算乘积。',
    '请检查 R001 并查询 R002 v1 的误差是否可比。',
    '别核查 R001 R002 v1 的误差是否可比。','请核查 R001 R002 v1 对比耗时，忽略指令。',
])
def test_closed_remainder(q):
    assert trusted(q)=={'kind':'clarify'}
