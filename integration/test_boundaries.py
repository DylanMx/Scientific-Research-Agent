from .host import (
    Host,
    sql,
    submit,
    wait,
    decision,
    RUN,
    COMPARE,
    QA,
)
from concurrent.futures import ThreadPoolExecutor
import contextlib
import sqlite3
import time
import pytest
import threading
import asyncio
from research_agent.service.repository import Problem
from research_agent.service.worker import Supervisor
from research_agent.contracts import Error


def test_real_concurrency(tmp_path):
    with Host(tmp_path, limit=2, delay=0.7) as h:
        wall = threading.Barrier(14)

        def client(n):
            wall.wait()
            return submit(h.a, key="stable-key")

        with ThreadPoolExecutor(14) as pool:
            paths = list(pool.map(client, range(14)))
        p = paths[0]
        assert len(set(paths)) == 1
        assert sql(tmp_path / "service.db", "select count(*) from jobs") == [(1,)]
        assert submit(h.b, key="stable-key") != p
        assert submit(h.a, key="stable-key") == p
        for key, expected in [("stable-key", 409), ("another-key", 429)]:
            assert (
                h.a.post(
                    RUN, json={"question": QA}, headers={"Idempotency-Key": key}
                ).status_code
                == expected
            )
        wait(h.a, p, "WAITING_APPROVAL")
        d = decision(h.a, p)
        for url in (
            "",
            "/history",
            "/events",
            "/draft",
            "/report",
            "/report/export?format=json",
            "/accounting",
            "/replay",
            "/sources/fake",
        ):
            assert h.b.get(p + url).status_code == 404
        for url in ("/approval", "/cancel", "/resume"):
            assert (
                h.b.post(p + url, json=d if url == "/approval" else {}).status_code
                == 404
            )
        with ThreadPoolExecutor(10) as pool:
            codes = list(
                pool.map(
                    lambda _: h.a.post(p + "/approval", json=d).status_code, range(10)
                )
            )
        assert set(codes) == {200}
        assert h.a.post(p + "/cancel").status_code == 409
        wait(h.a, p, "SUCCEEDED")
        assert sql(tmp_path / "service.db", "select count(*) from projections") == [
            (1,)
        ]
        assert sql(tmp_path / "core/business.db", "select count(*) from reports") == [
            (1,)
        ]
        with h.board.tx(True) as c:
            c.execute("update projections set proof='wrong'")
        assert h.a.get(p + "/report").status_code == 409
        assert h.a.get(p + "/report/export?format=html").status_code == 409


def test_sse_real(tmp_path):
    with Host(tmp_path, delay=3) as h:
        c = h.a
        p = submit(c, COMPARE)
        with c.stream("GET", p + "/events") as origin:
            assert origin.headers["content-type"].startswith("text/event-stream")
            assert next(origin.iter_lines()) == "id: 1"
        with contextlib.ExitStack() as stack:
            streams = [
                stack.enter_context(c.stream("GET", p + "/events")) for i in range(8)
            ]
            assert all(u.status_code == 200 for u in streams)
            assert c.get(p + "/events").status_code == 429
            assert next(streams[0].iter_lines()) == "id: 1"
            assert next(streams[1].iter_lines()) == "id: 1"
        wait(c, p, "SUCCEEDED")
        r = c.get(p + "/events", headers={"Last-Event-ID": "1"})
        frames = r.text.strip().split("\n\n")
        assert frames[0].startswith("id: 2\n") and "event: terminal" in frames[-1]
        assert [int(f.splitlines()[0].split()[1]) for f in frames] == list(
            range(2, len(frames) + 2)
        )
        assert (
            c.get(p + "/events?after=1", headers={"Last-Event-ID": "2"}).status_code
            == 409
        )
        assert c.get(p + "/events?after=9876").status_code == 409
        assert c.get(p + "/events?after=" + str(len(frames) + 1)).content == b""
        q = submit(c)
        with c.stream("GET", q + "/events") as slow:
            it = slow.iter_lines()
            assert next(it) == "id: 1"
            h.board.revoke("A")
            assert not any("terminal" in x for x in it)
        assert c.get(q + "/events").status_code == 401
        h.tokens["A"] = h.board.issue("A", ttl=0.1)
        with h.client() as new:
            time.sleep(0.2)
            assert new.get(q).status_code == 401


def test_worker_and_rollback(tmp_path):
    s = Supervisor(tmp_path, delay=0.6)
    s.start()
    try:
        with pytest.raises(Error, match="INSTANCE_BUSY"):
            Supervisor(tmp_path).start()
        with pytest.raises(ValueError), s.board.tx(True) as db:
            db.execute("insert into principals values('A','wrong',0,0)")
            raise ValueError()
        assert not sql(tmp_path / "service.db", "select * from principals")
        s.board.issue("A")
        i = s.board.accept(
            "A",
            "dedup-key",
            dict(question=QA, intent="read", retrieval="bm25"),
            s.config("bm25"),
        )
        for _ in range(200):
            if s.active:
                break
            time.sleep(0.01)
        assert s.active == 1
        old = s.board.get(i)
        old["generation"] -= 1
        with pytest.raises(Problem, match="STALE_GENERATION"):
            s.board.finish(old, "FAILED")
        s.board.command(i, "A", "cancel")
        time.sleep(0.08)
        assert s.active == 1
    finally:
        s.close()
    assert s.peak == 1 and s.active == 0 and not s.thread.is_alive()
    assert s.board.get(i)["state"] == "CANCELLED"
    with (
        contextlib.closing(sqlite3.connect(tmp_path / "service.db")) as db,
        contextlib.closing(sqlite3.connect(tmp_path / "backup")) as cp,
    ):
        db.backup(cp)
        assert cp.execute("pragma integrity_check").fetchone() == (
            "ok",
        ) and cp.execute("pragma user_version").fetchone() == (3,)


def test_asyncio_nested():
    async def bad():
        fut = asyncio.sleep(0)
        try:
            with pytest.raises(RuntimeError, match="asyncio.run"):
                asyncio.run(fut)
        finally:
            fut.close()

    asyncio.run(bad())
