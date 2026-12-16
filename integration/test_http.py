from .host import (
    Host,
    submit,
    decision,
    sql,
    wait,
    RUN,
    COMPARE,
    QA,
    POISSON,
    digest,
)
import hashlib
import pytest


@pytest.mark.parametrize("mode", ["SCRIPTED_LOCAL", "MOCK_HTTP"])
def test_closed_loop(tmp_path, mode):
    root = tmp_path / "service"
    with Host(root, mode=mode) as h:
        c = h.a
        for q in [QA, COMPARE, "查询方形网格 n=63 v1"]:
            p = submit(c, q)
            out = wait(c, p, "SUCCEEDED")
            assert out["outcome"] == "ANSWERED"
            if q == QA:
                f = out["result"]["facts"]
                assert (
                    c.get(p + "/sources/" + f["citation"]).json()["text"]
                    == f["extract"]
                )
        p = submit(c)
        wait(c, p, "WAITING_APPROVAL")
        d = decision(c, p)
        assert c.get(p + "/report").status_code == 409
        for x in (d | dict(owner="B"), d | dict(budget=20)):
            assert c.post(p + "/approval", json=x).status_code == 422
        assert (
            c.post(p + "/approval", json=d | dict(draft_digest="0" * 64)).status_code
            == 409
        )
        assert sql(root / "core/business.db", "select count(*) from reports") == [(0,)]
        assert c.post(p + "/approval", json=d).is_success
        wait(c, p, "SUCCEEDED")
        assert c.post(p + "/approval", json=d).is_success
        assert (
            c.post(p + "/approval", json=d | dict(decision="reject")).status_code == 409
        )
        assert c.get(p + "/replay").json()["effects"] == 1
        assert c.get(p + "/accounting").json()["paid_posts"] == 0
        for fmt in ("html", "json", "md"):
            r = c.get(p + "/report/export?format=" + fmt)
            assert (
                r.is_success
                and hashlib.sha256(r.content).hexdigest()
                == r.headers["X-Content-SHA256"]
            )
            if fmt == "json":
                obj = r.json()
                assert obj.pop("approval")["digest"] == digest(obj) == d["draft_digest"]
            else:
                assert d["draft_digest"] in r.text
        assert sql(root / "core/business.db", "select count(*) from operations") == [
            (1,)
        ]
        assert c.get(p + "/events").text.count("event: terminal") == 1


def test_headers(tmp_path):
    with Host(tmp_path) as h:
        c = h.a
        for r, n in [
            (c.put(RUN), 405),
            (c.post(RUN, content=b"x"), 415),
            (
                c.post(
                    RUN,
                    content=b'{"x":1,"x":2}',
                    headers={"Content-Type": "application/json"},
                ),
                400,
            ),
            (c.post(RUN, content="Z" * 9000), 413),
            (c.get(RUN, headers={"Authorization": "Bearer bad"}), 401),
            (c.get(RUN, headers={"Origin": "https://other.invalid"}), 403),
            (c.get(RUN, headers={"Host": "invalid"}), 403),
        ]:
            assert (
                r.status_code == n
                and r.json()["request_id"] == r.headers["x-request-id"]
                and r.headers["X-Content-Type-Options"] == "nosniff"
            )
            if n == 405:
                assert "allow" in r.headers
            if n == 401:
                assert "www-authenticate" in r.headers
        headers = {"Idempotency-Key": "12345678"}
        for body in [
            dict(question=QA, budget=1),
            dict(question=QA, role="admin"),
            dict(question=POISSON, intent="read"),
            dict(question=QA, intent="report"),
            dict(question=True),
        ]:
            assert c.post(RUN, json=body, headers=headers).status_code == 422
        assert sql(tmp_path / "service.db", "select count(*) from jobs") == [(0,)]
