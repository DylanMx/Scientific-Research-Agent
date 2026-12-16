import copy
import pytest
from research_agent.application import ApplicationService
from research_agent.contracts import Error
from research_agent.trace import verify

q = "Poisson P015 P031 v1 写研究报告"


def test_decisions(tmp_path):
    a = ApplicationService(tmp_path)
    s = a.start(q)
    r = s["run"]
    op = s["approval_id"]
    assert (
        s["status"] == "PENDING_APPROVAL"
        and a.resume(r)["status"] == "PENDING_APPROVAL"
    )
    assert a.pending_draft(r)["facts"]["records"] == ["P015", "P031"]
    with pytest.raises(Error, match="THREAD_FORBIDDEN"):
        ApplicationService(tmp_path, "stranger").get(r)
    with pytest.raises(Error):
        a.approve(r, "bad")
    with pytest.raises(Error):
        a.decide(r, op, "approve", "visitor")
    with pytest.raises(Error):
        a.report(r)
    out = a.approve(r, op)
    assert out["status"] == "COMPLETED" and a.approve(r, op) == out
    with pytest.raises(Error, match="APPROVAL_CONFLICT"):
        a.reject(r, op)
    with a.db.tx() as c:
        assert [
            c.execute("SELECT COUNT(*) FROM " + t).fetchone()[0]
            for t in ["operations", "reports"]
        ] == [1, 1]
    assert a.replay(r)["effects"] == 1
    assert a.cancel(r) == out
    for kind in ("md", "json", "html"):
        assert a.export(r, kind)["file"].endswith(kind)
    with pytest.raises(Error):
        a.export(r, "../py")


def test_zero_effect(tmp_path):
    a = ApplicationService(tmp_path)
    for target in ("CANCELLED", "REJECTED", "EXPIRED"):
        x = a.start(q)
        r = x["run"]
        op = x["approval_id"]
        if target == "CANCELLED":
            a.cancel(r)
        if target == "REJECTED":
            a.reject(r, op)
        if target == "EXPIRED":
            ApplicationService(tmp_path, clock=lambda: x["expires"] + 1).approve(r, op)
        assert a.get(r)["status"] == target and a.replay(r)["effects"] == 0
    with a.db.tx() as c:
        assert not c.execute("SELECT * FROM reports").fetchall()


def test_trace_negatives(tmp_path):
    a = ApplicationService(tmp_path)
    x = a.start(q)
    run = x["run"]
    a.approve(run, x["approval_id"])
    events = a.history(run)
    with pytest.raises(Error):
        verify(a.db, run, [events[0], events[-1]])
    for name in (
        "handoff",
        "response",
        "tool_started",
        "tool_result",
        "branch",
        "decision",
        "approval_created",
        "final_validation",
        "operation_commit",
        "terminal",
    ):
        i = next(i for i, r in enumerate(events) if r["type"] == name)
        changed = copy.deepcopy(events)
        changed[i]["payload"]["forged"] = True
        for bad in [
            events[:i] + events[i + 1 :],
            events[:i] + events[i:] + [events[-1]],
            changed,
        ]:
            with pytest.raises(Error):
                verify(a.db, run, bad)
    with a.db.tx(True) as c:
        c.execute("UPDATE operations SET receipt='{}'")
    with pytest.raises(Error):
        a.get(run)


def test_tamper_approval(tmp_path):
    a = ApplicationService(tmp_path)
    x = a.start(q)
    with a.db.tx(True) as c:
        c.execute("UPDATE approvals SET draft='{}'")
    with pytest.raises(Error, match="DRAFT_MISMATCH"):
        a.approve(x["run"], x["approval_id"])


def test_preference(tmp_path):
    a = ApplicationService(tmp_path)
    a.db.init()
    assert a.db.prefer("reading", "zh") == "zh"
    assert ApplicationService(tmp_path, "b").db.prefer("reading") is None
    assert a.db.prefer("reports") is None and a.db.prefer("reports", "en", -1) is None
    with pytest.raises(Error):
        a.db.prefer("admin", "root")


def test_qa_persistent(tmp_path):
    a = ApplicationService(tmp_path)
    for q0 in ("gPC 是什么", "查询 R011", "zzzzz", "比较 R001 R002 v1 误差"):
        s = a.start(q0)
        assert s["status"] in ("ANSWERED", "ABSTAINED", "CLARIFY")
        assert a.replay(s["run"])["terminal"] == 1
