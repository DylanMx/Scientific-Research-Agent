"""Only isolated local MockTransport requests. Kill the actual service process."""

from .host import Host, sql, submit, wait, decision, save
from pathlib import Path
import sys
import json
import traceback
from concurrent.futures import ThreadPoolExecutor

WINDOWS = "claimed before_core initialized before_reserve reserved sent received settled boundary partial waiting decided inside after_commit before_projection mismatch cancel".split()


def measure(root):
    def query(file, stmt):
        if not (root / file).exists():
            return []
        return sql(root / file, stmt)

    def lines(file):
        return (
            [json.loads(line) for line in (root / file).read_text().splitlines()]
            if (root / file).exists()
            else []
        )

    return dict(
        sends=lines("sends.jsonl"),
        ledger=query(
            "journal.db",
            "select run,step,logical,body,status,known,held,usage,sha from calls order by started",
        ),
        run=query("core/business.db", "select run,thread,owner,status from runs"),
        counts=query(
            "core/business.db",
            'select (select count(*) from operations),(select count(*) from reports),(select count(*) from events where type="terminal")',
        ),
        tasks=query("service.db", "select id,state,generation,code from jobs"),
        effects=query(
            "service.db",
            "select (select count(*) from projections), (select count(*) from events where kind='terminal')",
        ),
        processes=lines("process.jsonl"),
    )


def run(base, k):
    root = base / k
    try:
        root.mkdir(parents=True)
        opts = dict(mode="MOCK_HTTP")
        with Host(root, window=k, **opts) as h:
            path = submit(h.a, key="durable-01")
            if k in (
                "waiting",
                "decided",
                "inside",
                "after_commit",
                "mismatch",
                "cancel",
            ):
                wait(h.a, path, "WAITING_APPROVAL")
                d = decision(h.a, path)
                if k not in ("waiting", "mismatch", "cancel"):
                    assert h.a.post(path + "/approval", json=d).is_success
            if k not in ("waiting", "mismatch", "cancel"):
                assert h.p.wait(35) == 71
        before = measure(root)
        save(root / "observations.jsonl", before)
        if k == "mismatch":
            with h.board.tx(True) as c:
                c.execute("update bindings set thread='other'")
        with Host(root, **opts) as h:
            c = h.a
            assert submit(c, key="durable-01") == path
            if k == "mismatch":
                assert c.get(path + "/draft").status_code == 409
                with h.board.tx(True) as db:
                    db.execute("update jobs set state='QUEUED'")
            if k == "cancel":
                assert c.post(path + "/cancel").is_success
            j = wait(c, path)
            if j["state"] == "WAITING_APPROVAL":
                d = decision(c, path)
                assert c.post(path + "/approval", json=d).is_success
                j = wait(c, path)
            if k in ("reserved", "sent", "received"):
                assert c.get(path + "/accounting").json()["unknown"] == 1
                assert c.post(path + "/resume").status_code == 409
            if j["state"] == "SUCCEEDED":
                assert c.get(path + "/report").is_success
        after = measure(root)
        save(root / "observations.jsonl", after)
        assert len({x["pid"] for x in after["processes"]}) == 2
        assert len(after["run"]) == 1 and after["run"][0][0] == after["run"][0][1]
        if before["run"]:
            assert after["run"][0][0] == before["run"][0][0]
        expected = (
            "RECOVERY_REQUIRED"
            if k in ("initialized", "reserved", "sent", "received", "mismatch")
            else "FAILED"
            if k == "partial"
            else "CANCELLED"
            if k == "cancel"
            else "SUCCEEDED"
        )
        assert j["state"] == expected, (k, j["state"], j["code"])
        assert len(set(v["body"] for v in after["sends"])) == len(after["sends"])
        assert (
            after["counts"][0][0]
            == after["counts"][0][1]
            == after["effects"][0][0]
            == int(expected == "SUCCEEDED")
        )
        assert after["effects"][0][1] == int(expected != "RECOVERY_REQUIRED")
        if expected == "SUCCEEDED":
            assert len(after["sends"]) == len(after["ledger"]) == 6 and all(
                x[4] == "SETTLED" for x in after["ledger"]
            )
        if k in ("reserved", "sent", "received"):
            assert (
                before["ledger"] == after["ledger"]
                and before["sends"] == after["sends"]
                and after["ledger"][0][6] > 0
            )
        print(k, j["state"], len(after["sends"]), flush=True)
        return True
    except Exception:
        traceback.print_exc()
        print(k, "failure", flush=True)
        return False


if __name__ == "__main__":
    with ThreadPoolExecutor(2) as pool:
        ok = list(
            pool.map(lambda k: run(Path(sys.argv[1]), k), sys.argv[2:] or WINDOWS)
        )
    sys.exit(int(not all(ok)))
