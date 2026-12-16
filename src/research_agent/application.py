"""Application service. Principal is injected by the trusted local host."""

import asyncio
import json
import time
from pathlib import Path
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command
from .storage import Store, TERMINAL, KIND
from .contracts import require, digest
from .graph import GraphRuntime
from .workflow import Review
from .runtime import initial, Engine, error_code


class ApplicationService:
    def __init__(
        self,
        root=Path("artifacts/local"),
        owner="local",
        *,
        fault=None,
        clock=time.time,
        backend=None,
        retriever=None,
        purpose=None,
        listener=None,
    ):
        self.db = Store(root, owner)
        self.hook = fault or (lambda window: None)
        self.clock = clock
        self.checkpoints = self.db.root / "checkpoints.db"
        self.backend = backend
        self.retriever = retriever
        self.purpose = purpose
        self.listener = listener

    def engine(self, run, hybrid):
        def record(kind, **kw):
            if self.backend and kind in ("handoff", "response", "task_resolved"):
                # Re-entering a graph node may have persisted a journal receipt
                # or its event. Only an identical transition can be coalesced.
                for event in self.history(run):
                    if event["type"] == kind and event["payload"].get("step") == kw.get(
                        "step"
                    ):
                        require(event["payload"] == kw, "RECOVERY_REQUIRED")
                        return
            self.db.emit(run, kind, **kw)
            if self.listener:
                self.listener(run, kind)
            if kind == "tool_result":
                self.hook("partial")

        return Engine(
            self.db.root,
            hybrid=hybrid,
            method="B3",
            emit=record,
            backend=self.backend,
            restrict_external=bool(self.backend and self.backend.mode=="MOCK_HTTP" and self.retriever is not None and self.retriever.x is not None),
            retriever=self.retriever,
            purpose=self.purpose,
        )

    def start(self, question, *, hybrid=False, ttl=900, run_id=None):
        require(type(ttl) in (int, float) and 0 < ttl <= 900, "TTL")
        s = initial(question, run=run_id, owner=self.db.owner)
        run = s["run"]
        self.db.init()
        with self.db.claim(run):
            e = self.engine(run, hybrid)
            with self.db.tx(True) as c:
                c.execute(
                    "INSERT INTO runs VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        run,
                        self.db.owner,
                        run,
                        KIND,
                        "RUNNING",
                        e.reg.snapshot,
                        question,
                        int(hybrid),
                        s["start"],
                        s["expires"],
                        ttl,
                        None,
                        None,
                        "policy/4",
                    ),
                )
                self.db.event(
                    c,
                    run,
                    "initialize",
                    snapshot=e.reg.snapshot,
                    mode=e.mode,
                    policy="policy/4",
                )
            self.hook("initialized")
            return asyncio.run(self.drive(run, s, e))

    def get(self, run):
        return self.db.snapshot(run)

    status = get

    def list(self):
        with self.db.tx() as c:
            return [
                dict(x)
                for x in c.execute(
                    "SELECT run,status FROM runs WHERE owner=? ORDER BY started DESC LIMIT 100",
                    (self.db.owner,),
                )
            ]

    def history(self, run):
        with self.db.tx() as c:
            self.db.lookup(c, run)
            return [
                dict(row) | dict(payload=json.loads(row["payload"]))
                for row in c.execute(
                    "SELECT * FROM events WHERE run=? ORDER BY seq", (run,)
                )
            ]

    def events(self, run, after=0):
        require(type(after) is int and after >= 0, "CURSOR")
        return [
            {k: x[k] for k in ("seq", "run", "type", "ts", "payload")}
            for x in self.history(run)
            if x["seq"] > after
        ][:250]

    def accounting(self, run):
        events = self.history(run)
        if self.backend:
            return self.backend.summary(run)
        return dict(
            mode="SCRIPTED",
            attempts=sum(x["type"] == "handoff" for x in events),
            executed=sum(x["type"] == "tool_result" for x in events),
            paid_posts=0,
            known_cny=0,
            unknown=0,
        )

    def source(self, run, ref):
        self.replay(run)
        with self.db.tx() as c:
            r = self.db.lookup(c, run)
            require(
                r["status"] in ("ANSWERED", "COMPLETED", "PENDING_APPROVAL"), "STATUS"
            )
            records = [
                json.loads(x[0])
                for x in c.execute(
                    "SELECT body FROM evidence_records WHERE run=?", (run,)
                )
            ]
            sent = {
                key
                for e in c.execute(
                    "SELECT payload FROM events WHERE run=? AND type='final_validation'",
                    (run,),
                )
                for key in json.loads(e[0])["refs"]
            }
            trusted = [
                row
                for row in records
                if row["scope"]["task"] == r["task"]
                and row["execution_id"] in sent
                and row["result_hash"] == digest(row["data"])
            ]
            from .registry import by_name, SEARCH

            hits = by_name(trusted, SEARCH)["hits"]
            require(any(h["id"] == ref and h["match"] for h in hits), "NOT_DELIVERED")
            return next(h for h in hits if h["id"] == ref)

    def report(self, run):
        with self.db.tx() as c:
            r = self.db.lookup(c, run)
            require(self.db.receipt(c, r), "REPORT_MISSING")
            return json.loads(self.db.approval(c, r)["draft"])

    def pending_draft(self, run):
        with self.db.tx() as c:
            r = self.db.lookup(c, run)
            a = self.db.approval(c, r)
            require(a and r["status"] == "PENDING_APPROVAL", "STATUS")
            return json.loads(a["draft"])

    def export(self, run, fmt="json"):
        require(fmt in ("md", "json", "html"), "FORMAT")
        obj = self.report(run)
        from .reporting import render

        code = render(obj, fmt)
        folder = self.db.root / "exports"
        dest = folder / (run + "." + fmt)
        require(
            not getattr(folder, "is_junction", lambda: False)()
            and not folder.is_symlink()
            and not dest.is_symlink()
            and dest.resolve().is_relative_to(self.db.root.resolve()),
            "UNSAFE_PATH",
        )
        self.hook("export")
        from .reporting import publish

        publish(dest, code.encode())
        return dict(
            file=dest.name,
            sha256=__import__("hashlib").sha256(dest.read_bytes()).hexdigest(),
        )

    def decide(self, run, op, decision, reviewer=None):
        require((reviewer or self.db.owner) == self.db.owner, "THREAD_FORBIDDEN")
        self.get(run)
        with self.db.claim(run):
            with self.db.tx(True) as c:
                r = self.db.lookup(c, run)
                a = self.db.approval(c, r)
                require(
                    a and a["op"] == op and decision in ("approve", "reject"),
                    "APPROVAL_CONFLICT",
                )
                if a["decision"]:
                    require(a["decision"] == decision, "APPROVAL_CONFLICT")
                else:
                    require(r["status"] == "PENDING_APPROVAL", "APPROVAL_CONFLICT")
                    now = self.clock()
                    require(now >= a["expires"] - r["ttl"], "CLOCK_ROLLBACK")
                    if now > a["expires"]:
                        self.db.finish(
                            c, run, "EXPIRED", dict(status="EXPIRED", code="EXPIRED")
                        )
                    else:
                        c.execute(
                            "UPDATE approvals SET decision=?,reviewer=?,decided=? WHERE run=?",
                            (decision, self.db.owner, now, run),
                        )
                        self.db.event(c, run, "decision", op=op, decision=decision)
            self.hook("decided")
            return self._resume(run)

    def approve(self, run, op):
        return self.decide(run, op, "approve")

    def reject(self, run, op):
        return self.decide(run, op, "reject")

    def cancel(self, run):
        self.get(run)
        with self.db.tx(True) as c:
            r = self.db.lookup(c, run)
            if r["status"] not in TERMINAL and not self.db.receipt(c, r):
                self.db.finish(
                    c, run, "CANCELLED", dict(status="CANCELLED", code="USER_CANCEL")
                )
        return self.get(run)

    def resume(self, run):
        self.get(run)
        with self.db.claim(run):
            return self._resume(run)

    def _resume(self, run):
        state = self.get(run)
        if state["status"] in TERMINAL:
            return state
        if state["receipt"]:
            return self.reconcile(run)
        with self.db.tx() as c:
            r = self.db.lookup(c, run)
        require(self.checkpoints.exists(), "CHECKPOINT_MISSING")
        e = self.engine(run, bool(r["hybrid"]))
        require(e.reg.snapshot == r["snapshot"], "SNAPSHOT_MISMATCH")
        return asyncio.run(self.drive(run, None, e))

    def reconcile(self, run):
        with self.db.tx(True) as c:
            r = self.db.lookup(c, run)
            receipt = self.db.receipt(c, r)
            require(receipt, "RECEIPT_MISMATCH")
            self.db.finish(
                c, run, "COMPLETED", dict(status="COMPLETED", receipt=receipt)
            )
        return self.get(run)

    async def drive(self, run, s, e):
        cfg = {"configurable": {"thread_id": run}, "recursion_limit": 48}
        async with AsyncSqliteSaver.from_conn_string(str(self.checkpoints)) as saver:
            graph = GraphRuntime(e, hooks=Review(self.db, e, self.hook)).compile(saver)
            if s is None:
                snapshot = await graph.aget_state(cfg)
                st = snapshot.values
                require(
                    st and st.get("run") == run and st["owner"] == self.db.owner,
                    "CHECKPOINT_MISSING",
                )
                with self.db.tx(True) as c:
                    r = self.db.lookup(c, run)
                    a = self.db.approval(c, r)
                    require(
                        st["question"] == r["question"]
                        and st["expires"] == r["deadline"]
                        and st["start"] == r["started"],
                        "CHECKPOINT_MISMATCH",
                    )
                    if "scope" in st:
                        require(
                            st["scope"]["task"] == r["task"]
                            and st["scope"]["snapshot"] == r["snapshot"],
                            "CHECKPOINT_MISMATCH",
                        )
                    count = c.execute(
                        "SELECT count(*) FROM evidence_records WHERE run=?", (run,)
                    ).fetchone()[0]
                    if count != st.get("executed", 0):
                        require(not a, "CHECKPOINT_MISMATCH")
                        self.db.finish(
                            c,
                            run,
                            "FAILED",
                            dict(status="FAILED", code="INCOMPLETE_BLOCK"),
                        )
                        return_after_close = True
                    else:
                        return_after_close = False
                    if a:
                        if self.clock() > a["expires"] and not self.db.receipt(c, r):
                            self.db.finish(
                                c,
                                run,
                                "EXPIRED",
                                dict(status="EXPIRED", code="EXPIRED"),
                            )
                        elif a["decision"] and "review" in snapshot.next:
                            s = Command(resume=dict(op=a["op"], decision=a["decision"]))
                if return_after_close:
                    return self.get(run)
                if a and (not a["decision"] or self.get(run)["status"] == "EXPIRED"):
                    return self.get(run)
            try:
                state = await graph.ainvoke(s, cfg, durability="sync")
            except Exception as ex:
                if str(ex) in (
                    "RECOVERY_REQUIRED",
                    "UNKNOWN_CHARGE",
                    "JOURNAL_INCOMPLETE",
                ):
                    raise
                cur = self.get(run)
                if cur["receipt"]:
                    return self.reconcile(run)
                if cur["status"] in TERMINAL:
                    return cur
                if cur["status"] == "PENDING_APPROVAL":
                    raise
                with self.db.tx(True) as c:
                    self.db.finish(
                        c, run, "FAILED", dict(status="FAILED", code=error_code(ex))
                    )
                return self.get(run)
            current = self.get(run)
            if current["receipt"]:
                return self.reconcile(run)
            if current["status"] in TERMINAL or current["status"] == "PENDING_APPROVAL":
                return current
            out = state["result"]
            with self.db.tx(True) as c:
                self.db.finish(c, run, out["status"], out)
        return self.get(run)

    def replay(self, run):
        from .trace import verify

        mode = self.backend.mode if self.backend else "SCRIPTED"
        proof = verify(self.db, run, self.history(run), mode)
        if self.backend:
            proof.update(paid_posts=self.backend.summary(run)["paid_posts"])
        return proof
