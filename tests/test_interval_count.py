import pytest
from research_agent.tasks import trusted

@pytest.mark.parametrize("count",["三条","3组","三个"])
@pytest.mark.parametrize("version",["v1", "v2"])
def test_count_does_not_hide_version(count,version):
    suffix=f"这{count} {version} 实验记录，估计局部收敛阶"
    t=trusted("P015 P031 P127 "+suffix)
    assert t==dict(kind="order",records=["P015","P031","P127"],version=version)
    assert trusted("P015 P127 "+suffix)==dict(kind="clarify")
    assert trusted("P015 P031 P127 "+suffix+"，改用 "+("v2" if version=="v1" else "v1"))==dict(kind="clarify")
