"""Application SQLite is authoritative for effects. A different database stores graph checkpoints."""

from pathlib import Path
import json
import sqlite3
import time
import re
import contextlib
from .contracts import require, Error, digest, dump

KIND = "research/4"
TERMINAL = {
    "COMPLETED",
    "FAILED",
    "CLARIFY",
    "ANSWERED",
    "ABSTAINED",
    "REJECTED",
    "EXPIRED",
    "CANCELLED",
}
DDL = """
CREATE TABLE IF NOT EXISTS runs(
 run TEXT PRIMARY KEY,owner TEXT NOT NULL,thread TEXT UNIQUE,kind TEXT,status TEXT,snapshot TEXT,
 question TEXT,hybrid INTEGER,started REAL,deadline REAL,ttl REAL,task TEXT,output TEXT,policy TEXT);
CREATE TABLE IF NOT EXISTS approvals(
 run TEXT PRIMARY KEY REFERENCES runs,op TEXT UNIQUE,draft TEXT,digest TEXT,expires REAL,
 decision TEXT,reviewer TEXT,decided REAL);
CREATE TABLE IF NOT EXISTS reports(
 op TEXT PRIMARY KEY REFERENCES approvals(op),run TEXT UNIQUE REFERENCES runs,draft TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS operations(
 op TEXT PRIMARY KEY REFERENCES reports,run TEXT UNIQUE REFERENCES runs,receipt TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events(
 run TEXT REFERENCES runs,seq INTEGER,type TEXT,payload TEXT,ts REAL,owner TEXT,hash TEXT,PRIMARY KEY(run,seq));
CREATE UNIQUE INDEX IF NOT EXISTS unique_terminal ON events(run) WHERE type='terminal';
CREATE TABLE IF NOT EXISTS preferences(owner TEXT,namespace TEXT,language TEXT,expires REAL,version INTEGER,PRIMARY KEY(owner,namespace));
PRAGMA user_version=1;
"""


def valid_id(run):
    require(
        isinstance(run, str) and re.fullmatch("[a-f0-9]{32}", run), "THREAD_FORBIDDEN"
    )


class Store:
    def __init__(self, root, owner="local"):
        self.root = Path(root)
        self.owner = owner
        self.file = self.root / "business.db"

    @contextlib.contextmanager
    def tx(self, write=False):
        if not write:
            require(self.file.is_file(), "THREAD_FORBIDDEN")
        url = self.file.resolve().as_uri() + ("?mode=rwc" if write else "?mode=ro")
        with contextlib.closing(sqlite3.connect(url, uri=True, timeout=8)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            require(
                db.execute("PRAGMA user_version").fetchone()[0] == 1, "STORE_VERSION"
            )
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db

    def init(self):
        self.root.mkdir(exist_ok=True, parents=True)
        with contextlib.closing(sqlite3.connect(self.file, timeout=10)) as c, c:
            require(
                c.execute("PRAGMA user_version").fetchone()[0] in (0, 1),
                "STORE_VERSION",
            )
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript(DDL)

    @contextlib.contextmanager
    def claim(self, run):
        valid_id(run)
        with contextlib.closing(
            sqlite3.connect(self.root / ("lock-" + run + ".db"), timeout=0.15)
        ) as c:
            try:
                c.execute("BEGIN IMMEDIATE")
            except sqlite3.OperationalError as err:
                raise Error("RUN_BUSY") from err
            try:
                yield
            finally:
                c.rollback()

    def lookup(self, c, run):
        valid_id(run)
        r = c.execute(
            "SELECT * FROM runs WHERE run=? AND owner=?", (run, self.owner)
        ).fetchone()
        require(r and r["thread"] == run, "THREAD_FORBIDDEN")
        require(r["kind"] == KIND, "WRONG_RUN_KIND")
        require(r["policy"] == "policy/4", "POLICY_MISMATCH")
        return dict(r)

    def event(self, c, run, kind, **payload):
        prior = c.execute(
            "SELECT seq,hash,type FROM events WHERE run=? ORDER BY seq DESC LIMIT 1",
            (run,),
        ).fetchone()
        require(not prior or prior["type"] != "terminal", "ALREADY_TERMINAL")
        seq = prior["seq"] + 1 if prior else 1
        stamp = time.time()
        check = digest(
            [
                run,
                self.owner,
                seq,
                kind,
                payload,
                stamp,
                prior["hash"] if prior else "sra.trace/1",
            ]
        )
        c.execute(
            "INSERT INTO events VALUES (?,?,?,?,?,?,?)",
            (run, seq, kind, dump(payload), stamp, self.owner, check),
        )

    def emit(self, run, kind, **kw):
        with self.tx(True) as c:
            r = self.lookup(c, run)
            require(r["status"] != "CANCELLED", "CANCELLED")
            if kind == "task_resolved":
                c.execute("UPDATE runs SET task=? WHERE run=?", (kw["task"], run))
            self.event(c, run, kind, **kw)

    def finish(self, c, run, status, result):
        require(status in TERMINAL, "STATUS")
        r = self.lookup(c, run)
        if r["status"] in TERMINAL:
            require(
                status == r["status"] and dump(result) == r["output"],
                "TERMINAL_CONFLICT",
            )
            return
        c.execute(
            "UPDATE runs SET status=?,output=? WHERE run=?", (status, dump(result), run)
        )
        self.event(c, run, "terminal", status=status, output=digest(result))

    def approval(self, c, r):
        a = c.execute("SELECT * FROM approvals WHERE run=?", (r["run"],)).fetchone()
        if not a:
            return None
        a = dict(a)
        data = json.loads(a["draft"])
        require(
            a["digest"] == digest(data)
            and a["op"]
            == digest(
                [r["owner"], r["run"], KIND, r["snapshot"], r["task"], a["digest"]]
            ),
            "DRAFT_MISMATCH",
        )
        return a

    def receipt(self, c, r):
        a = self.approval(c, r)
        op = c.execute("SELECT * FROM operations WHERE run=?", (r["run"],)).fetchone()
        report = c.execute("SELECT * FROM reports WHERE run=?", (r["run"],)).fetchone()
        if not op and not report:
            return None
        require(
            op
            and report
            and a
            and a["decision"] == "approve"
            and a["reviewer"] == r["owner"]
            and a["decided"] <= a["expires"],
            "RECEIPT_MISMATCH",
        )
        expected = dict(
            run=r["run"],
            op=a["op"],
            draft=a["digest"],
            task=r["task"],
            snapshot=r["snapshot"],
        )
        require(
            op["op"] == report["op"] == a["op"]
            and report["draft"] == a["draft"]
            and op["receipt"] == dump(expected),
            "RECEIPT_MISMATCH",
        )
        return expected

    def snapshot(self, run):
        with self.tx() as c:
            r = self.lookup(c, run)
            a = self.approval(c, r)
            receipt = self.receipt(c, r)
            return dict(
                run=run,
                status=r["status"],
                kind=KIND,
                thread=run,
                approval_id=a["op"] if a else None,
                expires=a["expires"] if a else None,
                decision=a["decision"] if a else None,
                draft_digest=a["digest"] if a else None,
                receipt=receipt,
                output=json.loads(r["output"]) if r["output"] else None,
            )

    def prefer(self, namespace, language=None, seconds=300):
        require(
            namespace in ("reading", "reports") and language in ("zh", "en", None),
            "PREFERENCE",
        )
        with self.tx(language is not None) as c:
            if language:
                c.execute(
                    "INSERT OR REPLACE INTO preferences VALUES(?,?,?,?,1)",
                    (self.owner, namespace, language, time.time() + seconds),
                )
            row = c.execute(
                "SELECT language FROM preferences WHERE owner=? AND namespace=? AND version=1 AND expires>?",
                (self.owner, namespace, time.time()),
            ).fetchone()
            return row[0] if row else None
