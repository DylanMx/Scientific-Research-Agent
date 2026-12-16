"""One fenced supervisor. Never execute the sync facade on the ASGI loop."""

import time
import json
import threading
import sqlite3
import copy
from ..application import ApplicationService
from ..rag import load, lexical, encoder
from ..contracts import require, Error, digest
from ..science import Library
from ..tasks import trusted, bind, accepts
from .journal import Journal, contract_hash, PRICE
from .repository import Board, check, Problem, demand, one


class Supervisor:
    def __init__(
        self,
        root,
        *,
        vectors=False,
        mode="SCRIPTED_LOCAL",
        batch="L6",
        transport=None,
        approval=None,
        archive=None,
        ttl=900,
        hook=lambda window: None,
        limit=32,
        delay=0,
    ):
        self.board = Board(root, limit)
        self.root = self.board.root
        self.core = self.root / "core"
        self.mode = mode
        self.hook = hook
        self.ttl = ttl
        self.delay = delay
        self.batch = batch
        self.active = self.peak = 0
        self.stop = threading.Event()
        self.ready = False
        self.index = {"bm25": lexical()}
        if vectors:
            model = load()
            encoder()
            for name in ["dense", "rrf"]:
                obj = copy.copy(model)
                obj.default_method = name
                self.index[name] = obj
        require(mode != "LIVE" or vectors, "NO_WEIGHTS")
        self.journal = (
            None
            if mode == "SCRIPTED_LOCAL"
            else Journal(
                self.root / "journal.db",
                mode,
                transport=transport,
                approval=approval,
                archive=archive,
                hooks=hook,
            )
        )
        self.library = Library(self.root / "catalog.db")
        self.build = contract_hash()

    def config(self, method):
        demand(method in self.index, "RETRIEVAL_UNAVAILABLE", 422)
        return digest(
            [
                "research/4",
                "policy/4",
                "science/2",
                self.build,
                self.mode,
                self.batch,
                PRICE,
                method,
                self.index[method].snapshot,
                self.library.version,
                self.ttl,
            ]
        )

    def start(self):
        self.lock = sqlite3.connect(self.root / "supervisor.lock", timeout=0)
        try:
            self.lock.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError:
            self.lock.close()
            raise Error("INSTANCE_BUSY") from None
        ApplicationService(self.core).db.init()
        self.board.restart()
        self.thread = threading.Thread(target=self.loop, name="research-executor")
        self.ready = True
        self.thread.start()

    def close(self):
        self.ready = False
        self.stop.set()
        self.thread.join()
        self.lock.close()

    def app(self, j, listener=None):
        check(j)
        b = json.loads(j["body"])
        method = b["retrieval"]
        demand(
            j["config"] == self.config(method) and accepts(b["question"], b["intent"]),
            "CONFIG_MISMATCH",
        )
        return ApplicationService(
            self.core,
            j["owner"],
            backend=self.journal.bind(j, self.batch) if self.journal else None,
            retriever=self.index[method],
            purpose=b["intent"],
            listener=listener,
            fault=self.hook,
        )

    def validate(self, a, j):
        q = json.loads(j["body"])["question"]
        run = j["run"]
        with a.db.tx() as c:
            r = a.db.lookup(c, run)
            require(
                r["question"] == q
                and r["thread"] == j["thread"]
                and r["ttl"] == self.ttl,
                "CORE_MAPPING",
            )
            snap = digest(
                [
                    self.library.version,
                    a.retriever.snapshot,
                    "science/2",
                    self.mode == "LIVE" or self.mode=="MOCK_HTTP" and a.retriever.x is not None,
                ]
            )
            require(r["snapshot"] == snap, "SNAPSHOT_MISMATCH")
            if r["task"]:
                require(
                    r["task"]
                    in [
                        bind(q, t, j["owner"], run, snap)["task"]
                        for t in (trusted(q), {"kind": "clarify"})
                    ],
                    "TASK_MISMATCH",
                )
            start = c.execute(
                "select payload from events where run=? and seq=1", (run,)
            ).fetchone()
            require(
                json.loads(start[0])["mode"]
                == ("SCRIPTED" if not self.journal else self.mode),
                "CONFIG_MISMATCH",
            )
        return a.get(run)

    def report(self, j):
        demand(
            j["state"] == "SUCCEEDED" and j["outcome"] == "COMPLETED", "NOT_APPROVED"
        )
        a = self.app(j)
        s = self.validate(a, j)
        receipt = s["receipt"]
        with self.board.tx() as c:
            d = one(c, "select * from decisions where id=?", j["id"])
            p = one(c, "select * from projections where id=?", j["id"])
        demand(
            receipt
            and d
            and d["owner"] == j["owner"]
            and d["decision"] == "approve"
            and receipt["draft"] == j["draft"] == d["draft"]
            and p
            and receipt["op"] == j["op"] == d["op"] == p["op"]
            and p["proof"] == digest(receipt),
            "RECEIPT_MISMATCH",
        )
        a.replay(j["run"])
        return a.report(j["run"]) | dict(
            approval=dict(
                id=j["op"], digest=j["draft"], accepted_at=d["at"], proof=p["proof"]
            )
        )

    def draft(self, j):
        demand(j["state"] == "WAITING_APPROVAL", "NOT_PENDING")
        demand(time.time() <= j["expires"], "EXPIRED", 410)
        a = self.app(j)
        s = self.validate(a, j)
        demand(
            s["approval_id"] == j["op"]
            and s["draft_digest"] == j["draft"]
            and s["expires"] == j["expires"],
            "DRAFT_CONFLICT",
        )
        a.replay(j["run"])
        return a.pending_draft(j["run"])

    def loop(self):
        while not self.stop.is_set():
            try:
                j = self.board.claim()
            except sqlite3.OperationalError:
                self.stop.wait(0.08)
                continue
            if not j:
                self.stop.wait(0.05)
                continue
            self.active += 1
            self.peak = max(self.active, self.peak)
            try:
                self.handle(j)
            except Exception as exc:
                code = str(exc) if isinstance(exc, (Problem, Error)) else "INTERRUPTED"
                if self.journal and self.journal.blocked(j.get("run")):
                    code = "UNKNOWN_CHARGE"
                try:
                    self.board.finish(j, "RECOVERY_REQUIRED", code=code)
                except Exception:
                    self.ready = False
                    return
            finally:
                self.active -= 1

    def handle(self, j):
        i = j["id"]
        b = json.loads(j["body"])
        run = j["run"]
        self.hook("claimed")
        if self.delay:
            time.sleep(self.delay)

        def emit(run, kind):
            if kind in (
                "task_resolved",
                "tool_result",
                "checkpoint",
                "handoff",
                "final_validation",
            ):
                self.board.relay(j, a.history(run))
            if self.board.get(i)["state"] == "CANCEL_REQUESTED":
                raise Error("CANCELLED")

        a = self.app(j, emit)
        if self.journal and self.journal.blocked(run):
            raise Error("UNKNOWN_CHARGE")
        with a.db.tx() as c:
            exists = c.execute("select 1 from runs where run=?", (run,)).fetchone()
        with self.board.tx() as c:
            d = one(c, "select * from decisions where id=?", i)
        cancel = self.board.get(i)["state"] == "CANCEL_REQUESTED"
        if not exists:
            require(not d and not j["op"], "CORE_MAPPING")
            if self.journal:
                require(not self.journal.summary(run)["attempts"], "RECOVERY_REQUIRED")
            with self.board.tx() as c:
                require(
                    not one(
                        c, "select 1 from events where id=? and source is not null", i
                    ),
                    "CORE_MAPPING",
                )
            if cancel:
                return self.board.finish(j, "CANCELLED", "CANCELLED")
            self.hook("before_core")
            a.start(
                b["question"], run_id=run, hybrid=b["retrieval"] != "bm25", ttl=self.ttl
            )
        else:
            s = self.validate(a, j)
            if d:
                demand(
                    d["op"] == s["approval_id"] == j["op"]
                    and d["draft"] == s["draft_digest"] == j["draft"]
                    and d["owner"] == j["owner"]
                    and b["intent"] == "report",
                    "DRAFT_CONFLICT",
                )
                if s["status"] not in ("EXPIRED", "REJECTED", "COMPLETED"):
                    a.decide(run, d["op"], d["decision"])
            elif cancel:
                a.cancel(run)
            else:
                a.resume(run)
        s = self.validate(a, j)
        if (
            self.board.get(i)["state"] == "CANCEL_REQUESTED"
            and not s["receipt"]
            and not d
        ):
            a.cancel(run)
            self.board.relay(j, a.history(run))
            return self.board.finish(
                j, "CANCELLED", "CANCELLED", code="COOPERATIVE_STOP"
            )
        if self.journal and self.journal.blocked(run):
            raise Error("UNKNOWN_CHARGE")
        status = s["status"]
        out = s.get("output") or {}
        if status in ("PENDING_APPROVAL", "COMPLETED"):
            require(b["intent"] == "report" and s["approval_id"], "INTENT_CONFLICT")
        if status == "COMPLETED":
            require(d and d["decision"] == "approve", "APPROVAL_CONFLICT")
        if status == "FAILED" and out.get("code") in (
            "UNKNOWN_CHARGE",
            "RECOVERY_REQUIRED",
            "JOURNAL_INCOMPLETE",
        ):
            raise Error(out["code"])
        if status not in ("FAILED", "CANCELLED"):
            a.replay(run)
        self.board.relay(j, a.history(run))
        self.hook("before_projection")
        state = {
            "COMPLETED": "SUCCEEDED",
            "ANSWERED": "SUCCEEDED",
            "ABSTAINED": "SUCCEEDED",
            "CLARIFY": "SUCCEEDED",
            "PENDING_APPROVAL": "WAITING_APPROVAL",
        }.get(status, status)
        require(
            state
            in {
                "SUCCEEDED",
                "FAILED",
                "REJECTED",
                "EXPIRED",
                "CANCELLED",
                "WAITING_APPROVAL",
            },
            "INVALID_STATE",
        )
        self.board.finish(j, state, status, code=out.get("code"), a=s)
        import logging

        logging.getLogger("research.executor").info(
            "task=%s run=%s generation=%d mode=%s state=%s events=%d elapsed_ms=%d",
            i,
            run,
            j["generation"],
            self.mode,
            state,
            len(a.history(run)),
            (time.time() - j["created"]) * 1000,
        )
