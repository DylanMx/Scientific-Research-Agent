import asyncio
import httpx
import pytest
from research_agent.service.journal import Journal, MODEL, CAP, PRICE, cost, reservation
from research_agent.contracts import Error, digest
from research_agent.gateway import parse_request


def test_disabled(tmp_path):
    with pytest.raises(Error, match="LIVE_DISABLED"):
        Journal(tmp_path / "paid", "LIVE")
    assert not (tmp_path / "paid").exists()


@pytest.mark.parametrize(
    "fault", ["good", "usage", "model", "timeout", "finish", "cancel"]
)
def test_atomic(tmp_path, fault):
    sent = []
    body = parse_request("实验")
    usage = dict(
        prompt_tokens=10,
        completion_tokens=3,
        total_tokens=13,
        prompt_cache_miss_tokens=7,
        prompt_cache_hit_tokens=3,
    )
    assert cost(usage, 3) == 3812

    def mock(req):
        sent.append(1)
        if fault == "timeout":
            raise httpx.ReadTimeout("test")
        if fault == "cancel":
            raise asyncio.CancelledError()
        if fault == "usage":
            usage["total_tokens"] = True
        return httpx.Response(
            200,
            json=dict(
                model="bad" if fault == "model" else MODEL,
                usage=usage,
                choices=[
                    dict(
                        message=dict(role="assistant", content="{}"),
                        finish_reason="length" if fault == "finish" else "stop",
                    )
                ],
            ),
        )

    file = tmp_path / "journal"
    j = dict(id="x", owner="A", run="r", thread="r", config="cfg")

    def backend():
        return Journal(file, "MOCK_HTTP", transport=httpx.MockTransport(mock)).bind(j)

    def run(b=body, step="0", target=None):
        return asyncio.run(
            (target or backend()).generate_turn(b, "r", step, 0, "B3", 10)
        )

    if fault == "good":
        assert run() == run()
        with pytest.raises(Error, match="RECOVERY_REQUIRED"):
            run(parse_request("different"))
        backend_hash = backend().db.build
        with backend().db.tx() as c:
            row = c.execute("select * from calls").fetchone()
            assert row["known"] == 3812 and row["held"] == 0
            arch = {digest([backend_hash, PRICE, digest(body)]): dict(row)}
            c.execute("update calls set reply='{}'")
        with pytest.raises(Error, match="JOURNAL_INCOMPLETE"):
            run()
        replay = Journal(tmp_path / "archive", "REPLAY", archive=arch).bind(j)
        assert (
            run(target=replay)["content"] == "{}"
            and not replay.summary("r")["attempts"]
        )
        with pytest.raises(Error, match="REPLAY_MISMATCH"):
            run(parse_request("other"), target=replay)
    elif fault == "finish":
        for _ in range(2):
            with pytest.raises(Error, match="FINISH"):
                run()
        assert backend().summary("r")["known_e8"] == 3812
    else:
        with pytest.raises(Error, match="UNKNOWN"):
            run()
        with pytest.raises(Error, match="UNKNOWN"):
            run(step="1")
        assert backend().summary("r")["held_e8"] == reservation(body)
    assert len(sent) == 1


def test_budget_and_rate(tmp_path):
    db = Journal(
        tmp_path / "j", "MOCK_HTTP", transport=httpx.MockTransport(lambda r: None)
    )
    body = parse_request("abc")
    db.reserve("r", "0", "key", body, "L6")
    with db.tx() as c:
        c.execute("update calls set status='SETTLED',known=?,held=0,reply='{}'", (CAP,))
    with pytest.raises(Error, match="BUDGET_EXHAUSTED"):
        db.reserve("r", "1", "another", body, "L6")
    with db.tx() as c:
        c.execute("update control set identity='changed'")
    with pytest.raises(Error, match="RATE_MISMATCH"):
        db.reserve("r", "1", "another", body, "L6")
