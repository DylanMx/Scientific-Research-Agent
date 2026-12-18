"""Distinguish a topical pause from a new delivery. No evaluation prompts."""
import pytest
from research_agent.tasks import trusted, resolve
from research_agent.business import analyze
from research_agent.goals import covered


@pytest.mark.parametrize("q", [
    "请核对 R037 与 R092 v2，耗时是否可比？",
    "在 v2 中，请检查 R037、R092: 执行时间能比较吗？",
    "Verify R037 and R092 in v2, are their runtimes comparable?",
    "复核历史记录时，检查 v2 R037 和 R092，运行时间可比吗？",
])
def test_topic_uses_exact_original_roles(q):
    t = dict(kind="compare", version="v2", records=["R037", "R092"], metric="runtime_seconds")
    assert resolve(q, t) == t and trusted(q) == t and covered(q, t)
    mark, = [x for x in analyze(q).evidence if x[-1]=="topic-predicate"]
    assert q[mark[0]:mark[1]] in ",，:："
    for change in ({"records":t["records"][::-1]}, {"version":"v1"}, {"metric":"relative_l2"}):
        with pytest.raises(ValueError):
            resolve(q, t | change)


@pytest.mark.parametrize("q", [
    "核查 R037 与 R092 v2，给出耗时比较并报告置信区间",
    "给出 R037 与 R092 v2，耗时是否可比？",
    "核查 R037 与 R092 v2，另查 R093，耗时是否可比？",
    "核查 R037 与 R092 v2；比较耗时",
    "核查 R037 与 R092 v2：再比较耗时",
    "禁止检查 R037 与 R092 v2，时间是否可比",
    "核对 R037 与 R092 v2 的参数，时间是否可比",
    "核对 R037 与 R092 v2，时间是否可比？写回结果",
    "Read R037 and R092 in v2, are their runtimes comparable?",
])
def test_read_or_second_operation_cannot_disappear(q):
    assert trusted(q) == dict(kind="clarify")
    with pytest.raises(ValueError):
        resolve(q, dict(kind="compare", version="v2", records=["R037","R092"], metric="runtime_seconds"))
