"""Fresh negative controls. No access to any evaluation set or paid service."""

import copy
import pytest
from research_agent.contracts import Error, digest
from research_agent.tasks import resolve
from research_agent.application import ApplicationService
from research_agent.trace import verify
from research_agent.gateway import payload
from research_agent.science import Library


@pytest.mark.parametrize(
    "question,bad",
    [
        ("比较 R069 v2", dict(kind="lookup", records=["R069"], version="v2")),
        (
            "比较 P031 P127 v1 误差",
            dict(kind="order", records=["P031", "P127"], version="v1"),
        ),
        (
            "统计 R069 R071 v2 误差",
            dict(
                kind="compare",
                records=["R069", "R071"],
                version="v2",
                metric="relative_l2",
            ),
        ),
        ("请比较两组耗时", dict(kind="qa", topic="请比较两组耗时", version="v1")),
        ("查询 R069a v2", dict(kind="lookup", records=["R069"], version="v2")),
    ],
)
def test_intent(question, bad):
    with pytest.raises(Error, match="TASK_MISMATCH"):
        resolve(question, bad)


def test_filter_corruption(tmp_path):
    import sqlite3

    lib = Library(tmp_path / "x.db")
    with sqlite3.connect(lib.path) as db:
        db.execute("UPDATE experiments SET case_id='absent' WHERE record='R012'")
    with pytest.raises(Error, match="RECORD_MISMATCH"):
        lib.query("v1", case="absent")


def test_overflow():
    with pytest.raises(Error, match="CONTEXT_LIMIT"):
        payload([dict(role="user", content="长" * 18000)])


def test_rehashed(tmp_path):
    a = ApplicationService(tmp_path)
    s = a.start("请写 Poisson P015 P031 v1 研究报告")
    run = s["run"]
    a.approve(run, s["approval_id"])
    real = a.history(run)
    for event, key in [
        ("tool_requested", "args"),
        ("tool_started", "tool"),
        ("operation_commit", "op"),
        ("initialize", "policy"),
        ("turn_validated", "count"),
        ("final_validation", "refs"),
    ]:
        changed = copy.deepcopy(real)
        target = next(e for e in changed if e["type"] == event)
        p = target["payload"]
        p[key] = (
            1
            if key == "count"
            else list(reversed(p[key]))
            if key == "refs"
            else "wrong"
        )
        previous = "sra.trace/1"
        for e in changed:
            previous = e["hash"] = digest(
                [run, e["owner"], e["seq"], e["type"], e["payload"], e["ts"], previous]
            )
        with pytest.raises(Error):
            verify(a.db, run, changed)


def test_no_approval_if_plot_changed(tmp_path):
    a = ApplicationService(tmp_path)
    s = a.start("Poisson P031 P063 v1 研究报告")
    next(tmp_path.rglob("*.svg")).write_bytes(b"broken")
    with pytest.raises(Error, match="ARTIFACT_MISMATCH"):
        a.approve(s["run"], s["approval_id"])
    with a.db.tx() as c:
        assert not c.execute("SELECT * FROM reports").fetchall()
