"""Crash points are injectable only by the private test harness."""

import time
from langgraph.graph import END
from langgraph.types import interrupt
from .contracts import require, digest, dump
from .runtime import result


class Review:
    def __init__(self, store, engine, hook):
        self.db = store
        self.e = engine
        self.hook = hook

    def attach(self, g):
        g.add_node("propose", self.propose)
        g.add_node("review", self.review)
        g.add_node("apply", self.apply)
        g.add_edge("propose", "review")
        g.add_edge("review", "apply")
        g.add_edge("apply", END)

    def boundary(self, s):
        self.hook("boundary")

    def verify(self, s):
        from .tasks import bind

        require(
            s["scope"]
            == bind(
                s["question"], s["task"], s["owner"], s["run"], self.e.reg.snapshot
            ),
            "SCOPE",
        )
        rows = self.e.reg.validate(s, s["result"]["refs"])
        require(
            s["task"]["kind"] in ("report", "comparison_report")
            and s["result"] == result(s["task"], rows)
            and s["result"]["status"] == "DRAFT",
            "DRAFT_MISMATCH",
        )
        return s["result"]

    def propose(self, s):
        d = self.verify(s)
        run = s["run"]
        with self.db.tx(True) as c:
            r = self.db.lookup(c, run)
            require(
                r["status"] in ("RUNNING", "PENDING_APPROVAL")
                and r["task"] == s["scope"]["task"],
                "STATE_MISMATCH",
            )
            op = digest(
                [r["owner"], run, r["kind"], r["snapshot"], r["task"], digest(d)]
            )
            old = self.db.approval(c, r)
            if not old:
                until = time.time() + r["ttl"]
                c.execute(
                    "INSERT INTO approvals VALUES(?,?,?,?,?,NULL,NULL,NULL)",
                    (run, op, dump(d), digest(d), until),
                )
                c.execute(
                    "UPDATE runs SET status='PENDING_APPROVAL' WHERE run=?", (run,)
                )
                self.db.event(c, run, "approval_created", op=op, draft=digest(d))
            else:
                require(old["op"] == op, "APPROVAL_CONFLICT")
        return dict(approval=dict(op=op, draft=digest(d)))

    def review(self, s):
        value = interrupt(s["approval"])
        require(
            value["op"] == s["approval"]["op"]
            and value["decision"] in ("approve", "reject"),
            "APPROVAL_CONFLICT",
        )
        return dict(decision=value["decision"])

    def apply(self, s):
        run = s["run"]
        draft = self.verify(s)
        with self.db.tx(True) as c:
            r = self.db.lookup(c, run)
            a = self.db.approval(c, r)
            require(
                a
                and a["op"] == s["approval"]["op"]
                and a["digest"] == digest(draft)
                and a["reviewer"] == self.db.owner
                and a["decision"] == s["decision"]
                and r["task"] == s["scope"]["task"],
                "APPROVAL_CONFLICT",
            )
            existing = self.db.receipt(c, r)
            if existing:
                return dict(receipt=existing)
            require(r["status"] == "PENDING_APPROVAL", "STATUS")
            if a["decision"] == "reject":
                self.db.finish(
                    c, run, "REJECTED", dict(status="REJECTED", code="REVIEW_REJECTED")
                )
                return {}
            if not a["decided"] <= time.time() <= a["expires"]:
                self.db.finish(
                    c, run, "EXPIRED", dict(status="EXPIRED", code="EXPIRED")
                )
                return {}
            self.hook("before_write")
            c.execute("INSERT INTO reports VALUES(?,?,?)", (a["op"], run, a["draft"]))
            self.hook("inside")
            receipt = dict(
                run=run,
                op=a["op"],
                draft=a["digest"],
                task=r["task"],
                snapshot=r["snapshot"],
            )
            c.execute(
                "INSERT INTO operations VALUES(?,?,?)", (a["op"], run, dump(receipt))
            )
            self.db.event(
                c, run, "operation_commit", receipt=digest(receipt), op=a["op"]
            )
        self.hook("after_commit")
        return dict(receipt=receipt)
