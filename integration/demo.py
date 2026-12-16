"""A real single-host HTTP demonstration using disposable accounts and no paid provider."""
import argparse
import hashlib
import json
import tempfile
from pathlib import Path
from .host import Host, QA, COMPARE, POISSON, submit, wait, decision, sql


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--vectors", action="store_true")
    args = p.parse_args()
    with tempfile.TemporaryDirectory() as t:
        root = Path(t)
        with Host(root, vectors=args.vectors) as h:
            for query, method in [
                (QA, "dense" if args.vectors else "bm25"),
                (COMPARE, "bm25"),
                (POISSON, "rrf" if args.vectors else "bm25"),
            ]:
                c = h.a
                url = submit(c, query, method=method)
                assert h.b.get(url).status_code == 404
                out = wait(c, url)
                if query == POISSON:
                    assert out["state"] == "WAITING_APPROVAL"
                    vote = decision(c, url)
                    for _ in range(2):
                        assert c.post(url + "/approval", json=vote).is_success
                    out = wait(c, url, "SUCCEEDED")
                    r = c.get(url + "/report/export?format=html")
                    assert r.status_code == 200 and hashlib.sha256(r.content).hexdigest() == r.headers["X-Content-SHA256"]
                    assert sql(root / "core/business.db", "select count(*) from operations") == [(1,)]
                    assert sql(root / "core/business.db", "select count(*) from reports") == [(1,)]
                expected = "COMPLETED" if query == POISSON else "ANSWERED"
                assert out["state"] == "SUCCEEDED" and out["outcome"] == expected, out
                assert c.get(url + "/accounting").json()["paid_posts"] == 0
                events = c.get(url + "/events")
                assert events.text.count("event: terminal") == 1
                print(json.dumps(dict(question=query, retrieval=method, state=out["state"],
                                      outcome=out["outcome"], receipts=int(query == POISSON),
                                      pid=h.p.pid, provider_posts=0), ensure_ascii=False))


if __name__ == "__main__":
    main()
