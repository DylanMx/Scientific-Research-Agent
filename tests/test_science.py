import asyncio
import sqlite3
import copy
import math
import pytest
from research_agent.contracts import Error, dump
from research_agent.runtime import ManualRuntime, Engine
from research_agent.science import Library, compare, describe, order
from research_agent.registry import COMPARE, stage_path


def test_sql(tmp_path):
    d = Library(tmp_path / "x")
    assert (
        len(d.query("v1", case="C00")) == 6
        and len(d.query("v2", case="a' OR 1=1 --")) == 0
    )
    assert d.get("R001", "v1") != d.get("R001", "v2")
    assert not d.get("P015", "v2")
    with pytest.raises(Error):
        d.query("v3")
    with pytest.raises(Error):
        d.query("v1", limit=500)


def test_math_oracle(tmp_path):
    d = Library(tmp_path / "x")
    a, b, c = [d.get(i, "v1") for i in ["R001", "R002", "R003"]]
    assert compare(a, b, "relative_l2")["value"] == "25.00000000"
    r = describe([a, c], "relative_l2")
    x = c["relative_l2"]["value"]
    assert r["mean"] == pytest.approx((0.04 + x) / 2)
    assert r["sample_std"] == pytest.approx(abs(0.04 - x) / math.sqrt(2))
    assert r["population_std"] == pytest.approx(abs(0.04 - x) / 2)
    assert describe([a], "relative_l2")["sample_std"] is None
    with pytest.raises(Error):
        describe([a, a], "relative_l2")
    assert describe([d.get("R147", "v1")], "relative_l2")["n"] == 0
    assert d.get("R146", "v1")["relative_l2"]["value"] == 0
    assert not compare(d.get("R146", "v1"), d.get("R145", "v1"), "relative_l2")[
        "comparable"
    ]
    assert (
        "hardware_id"
        in compare(d.get("R029", "v1"), d.get("R030", "v1"), "runtime_seconds")[
            "reasons"
        ]
    )
    with pytest.raises(Error):
        order([d.get("P031", "v1"), d.get("P015", "v1")])
    with pytest.raises(Error):
        order([a, b])


def test_tamper(tmp_path):
    d = Library(tmp_path / "x")
    a = d.get("R001", "v1")
    a["relative_l2"]["value"] = 0.03
    with sqlite3.connect(d.path) as c:
        c.execute("UPDATE experiments SET body=? WHERE record='R001'", (dump(a),))
    with pytest.raises(Error, match="RECORD_DIGEST"):
        d.get("R001", "v1")


def test_preparation(tmp_path):
    e = Engine(tmp_path)
    exp = [
        (COMPARE, dict(records=["R001", "R002"], version="v1", metric="relative_l2"))
    ]
    for patch in [
        dict(records=["R003", "R004"]),
        dict(version="v2"),
        dict(metric="runtime_seconds"),
        dict(old=10, new=11),
        dict(trusted=True),
    ]:
        with pytest.raises(Error):
            e.reg.prepare([dict(name=COMPARE, args=exp[0][1] | patch)], exp)
    with pytest.raises(Error):
        e.reg.prepare([dict(name="commit_report", args={})], [])
    with pytest.raises(Error):
        stage_path(tmp_path, {}, "../other")


@pytest.mark.parametrize(
    "q,status",
    [
        ("gPC 的系数", "ANSWERED"),
        ("查询 R001 v1", "ANSWERED"),
        ("Poisson P015 P031 v1 收敛阶", "ANSWERED"),
        ("查询 R001", "CLARIFY"),
        ("查询 R900 v1", "ABSTAINED"),
        ("比较 R001 R002 v1 误差", "ANSWERED"),
        ("Poisson P015 P031 P063 v1 研究报告", "DRAFT"),
        ("zzzzabc", "ABSTAINED"),
    ],
)
def test_manual(tmp_path, q, status):
    e = Engine(tmp_path)
    s = asyncio.run(ManualRuntime(e).run(q))
    assert s["result"]["status"] == status
    assert s["executed"] == s["delivered"] == s["requested"]
    if s["executed"]:
        rows = e.reg.validate(s, s["result"]["refs"])
        assert len(rows) == s["executed"]
        with pytest.raises(Error):
            e.reg.validate(s, [])
        altered = copy.deepcopy(s)
        altered["history"][-1]["content"] = '{"trusted":true}'
        with pytest.raises(Error):
            e.reg.validate(altered)
        altered = copy.deepcopy(s)
        altered["scope"]["owner"] = "b"
        with pytest.raises(Error):
            e.reg.validate(altered)
        if status == "DRAFT":
            assert s["result"]["facts"]["facts"]["orders"][0] == pytest.approx(
                2.002087242820401
            )
            assert s["result"]["facts"]["source"]["doc"] == "poisson"
            assert all(v["inputs"] for v in rows[2:])
