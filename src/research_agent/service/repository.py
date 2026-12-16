"""SQLite is the work queue. No in-memory acknowledgement before commit."""

import contextlib
import sqlite3
import hashlib
import time
import secrets
import json
import uuid
import re
from pathlib import Path
from ..contracts import digest, dump, require

FINAL = {"SUCCEEDED", "FAILED", "EXPIRED", "REJECTED", "CANCELLED"}
DDL = """
CREATE TABLE IF NOT EXISTS principals(name TEXT PRIMARY KEY,hash TEXT UNIQUE,expires REAL,revoked INTEGER);
CREATE TABLE IF NOT EXISTS jobs(
 id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES principals(name),key TEXT,body TEXT,hash TEXT,
 state TEXT,generation INTEGER, created REAL,updated REAL,config TEXT,outcome TEXT,code TEXT,
 op TEXT,draft TEXT,expires REAL,UNIQUE(owner,key));
CREATE INDEX IF NOT EXISTS recent ON jobs(owner,created DESC,id DESC);
CREATE INDEX IF NOT EXISTS queue ON jobs(state,created);
CREATE TABLE IF NOT EXISTS bindings(id TEXT PRIMARY KEY REFERENCES jobs,run TEXT UNIQUE,thread TEXT UNIQUE,seal TEXT);
CREATE TABLE IF NOT EXISTS decisions(id TEXT PRIMARY KEY REFERENCES jobs,owner TEXT,op TEXT,draft TEXT,decision TEXT,at REAL);
CREATE TABLE IF NOT EXISTS projections(id TEXT PRIMARY KEY REFERENCES jobs,op TEXT UNIQUE,proof TEXT);
CREATE TABLE IF NOT EXISTS events(id TEXT REFERENCES jobs,seq INTEGER,kind TEXT,detail TEXT,at REAL,source TEXT,PRIMARY KEY(id,seq),UNIQUE(id,source));
CREATE UNIQUE INDEX IF NOT EXISTS terminal ON events(id) WHERE kind='terminal';
PRAGMA user_version=3;
"""


class Problem(Exception):
    def __init__(self, status, code):
        self.status = status
        self.code = code
        super().__init__(code)


def demand(value, code, status=409):
    if not value:
        raise Problem(status, code)


def one(c, sql, *args):
    row = c.execute(sql, args).fetchone()
    return dict(row) if row else None


def secure(root):
    root = Path(root).absolute()
    for p in (*root.parents, root):
        require(
            not p.is_symlink() and not getattr(p, "is_junction", lambda: False)(),
            "UNSAFE_PATH",
        )
    root.mkdir(exist_ok=True, parents=True)
    for p in root.rglob("*"):
        require(
            not p.is_symlink() and not getattr(p, "is_junction", lambda: False)(),
            "UNSAFE_PATH",
        )
    return root


def encode(token):
    return hashlib.sha256(token.encode()).hexdigest()


def seal(j):
    return digest([j[k] for k in ("id", "owner", "hash", "run", "thread", "config")])


def event(c, i, kind, text, source=None):
    c.execute(
        "INSERT OR IGNORE INTO events SELECT ?,coalesce(max(seq),0)+1,?,?,?,? FROM events WHERE id=?",
        (i, kind, text, time.time(), source, i),
    )


def lookup(c, i, user=None):
    j = one(
        c,
        "SELECT j.*,b.run,b.thread,b.seal FROM jobs j LEFT JOIN bindings b USING(id) WHERE j.id=?",
        i,
    )
    demand(j and (user is None or j["owner"] == user), "NOT_FOUND", 404)
    return j


def check(j):
    demand(
        j["run"]
        and j["run"] == j["thread"]
        and j["seal"] == seal(j)
        and digest(json.loads(j["body"])) == j["hash"],
        "BINDING_MISMATCH",
    )


def change(c, j, state, outcome=None, code=None):
    demand(j["state"] not in FINAL, "TERMINAL")
    ok = c.execute(
        "UPDATE jobs SET state=?,updated=?,outcome=?,code=? WHERE id=? AND generation=? AND state=?",
        (state, time.time(), outcome, code, j["id"], j["generation"], j["state"]),
    )
    demand(ok.rowcount == 1, "STALE_GENERATION")
    event(c, j["id"], "terminal" if state in FINAL else "state", state)


class Board:
    def __init__(self, root, limit=32):
        self.root = secure(root)
        self.path = self.root / "service.db"
        self.limit = limit
        with contextlib.closing(sqlite3.connect(self.path)) as c:
            require(
                c.execute("pragma user_version").fetchone()[0] in (0, 3),
                "STORE_VERSION",
            )
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript("BEGIN IMMEDIATE;" + DDL + "COMMIT;")

    @contextlib.contextmanager
    def tx(self, write=False):
        with contextlib.closing(sqlite3.connect(self.path, timeout=1)) as c, c:
            c.row_factory = sqlite3.Row
            c.execute("PRAGMA foreign_keys=ON")
            c.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield c

    def issue(self, user, ttl=86400):
        require(user in ("A", "B") and 0 < ttl <= 604800, "PRINCIPAL")
        raw = secrets.token_urlsafe(36)
        with self.tx(True) as c:
            c.execute(
                "INSERT INTO principals VALUES(?,?,?,0) ON CONFLICT(name) DO UPDATE SET hash=excluded.hash,expires=excluded.expires,revoked=0",
                (user, encode(raw), time.time() + ttl),
            )
        return raw

    def revoke(self, user):
        with self.tx(True) as c:
            c.execute("UPDATE principals SET revoked=1 WHERE name=?", (user,))

    def user(self, token):
        with self.tx() as c:
            r = one(
                c,
                "SELECT name FROM principals WHERE hash=? AND expires>? AND revoked=0",
                encode(token),
                time.time(),
            )
        demand(r, "AUTH_REQUIRED", 401)
        return r["name"]

    def accept(self, user, key, body, config):
        demand(re.fullmatch("[a-zA-Z0-9_.-]{8,96}", key), "KEY_REQUIRED", 422)
        h = digest(body)
        with self.tx(True) as c:
            old = one(c, "select id,hash from jobs where owner=? and key=?", user, key)
            if old:
                demand(h == old["hash"], "IDEMPOTENCY_CONFLICT")
                return old["id"]
            demand(
                c.execute(
                    "select count(*) from jobs where state in ('QUEUED','RUNNING','CANCEL_REQUESTED','WAITING_APPROVAL')"
                ).fetchone()[0]
                < self.limit,
                "FULL",
                429,
            )
            demand(
                c.execute("select count(*) from jobs").fetchone()[0] < 10000,
                "ARCHIVE_REQUIRED",
                429,
            )
            i, run = uuid.uuid4().hex, uuid.uuid4().hex
            now = time.time()
            c.execute(
                "insert into jobs(id,owner,key,body,hash,state,generation,created,updated,config) values(?,?,?,?,?,'QUEUED',0,?,?,?)",
                (i, user, key, dump(body), h, now, now, config),
            )
            c.execute(
                "insert into bindings values(?,?,?,?)",
                (
                    i,
                    run,
                    run,
                    seal(
                        dict(
                            id=i, owner=user, hash=h, run=run, thread=run, config=config
                        )
                    ),
                ),
            )
            event(c, i, "state", "QUEUED")
            return i

    def restart(self):
        with self.tx(True) as c:
            for row in c.execute("select * from jobs where state='RUNNING'").fetchall():
                change(c, dict(row), "QUEUED")

    def claim(self):
        with self.tx(True) as c:
            j = one(
                c,
                "select * from jobs where state in ('QUEUED','CANCEL_REQUESTED') or (state='WAITING_APPROVAL' and expires<?) order by created limit 1",
                time.time(),
            )
            if not j:
                return None
            if j["state"] != "CANCEL_REQUESTED":
                change(c, j, "RUNNING")
            c.execute("update jobs set generation=generation+1 where id=?", (j["id"],))
            return lookup(c, j["id"])

    def get(self, i, user=None):
        with self.tx() as c:
            return lookup(c, i, user)

    def command(self, i, user, action, cmd=None):
        with self.tx(True) as c:
            j = lookup(c, i, user)
            check(j)
            state = j["state"]
            old = one(c, "select * from decisions where id=?", i)
            if action == "cancel":
                if state in ("CANCEL_REQUESTED", "CANCELLED"):
                    return
                demand(
                    not old and state in ("QUEUED", "RUNNING", "WAITING_APPROVAL"),
                    "CANCEL_CONFLICT",
                )
                change(c, j, "CANCEL_REQUESTED")
            elif action == "resume":
                demand(
                    state == "RECOVERY_REQUIRED" and j["code"] == "INTERRUPTED",
                    "MANUAL_RECONCILIATION",
                )
                change(c, j, "QUEUED")
            else:
                if cmd is None:
                    raise Problem(422, "MISSING_APPROVAL")
                demand(
                    cmd
                    and cmd.approval_id == j["op"]
                    and cmd.draft_digest == j["draft"],
                    "DRAFT_CONFLICT",
                )
                if old:
                    demand(
                        old["decision"] == cmd.decision and old["owner"] == user,
                        "DECISION_CONFLICT",
                    )
                    return
                demand(
                    state != "EXPIRED" and time.time() <= j["expires"], "EXPIRED", 410
                )
                demand(
                    state == "WAITING_APPROVAL" and time.time() >= j["updated"],
                    "APPROVAL_CONFLICT",
                )
                c.execute(
                    "insert into decisions values(?,?,?,?,?,?)",
                    (i, user, j["op"], j["draft"], cmd.decision, time.time()),
                )
                change(c, j, "QUEUED")

    def history(self, i, user, after=0):
        with self.tx() as c:
            j = lookup(c, i, user)
            n = c.execute("select max(seq) from events where id=?", (i,)).fetchone()[0]
            demand(0 <= after <= n, "CURSOR_CONFLICT")
            rows = [
                dict(x)
                for x in c.execute(
                    "select seq,kind,detail,at from events where id=? and seq>? order by seq limit 32",
                    (i, after),
                )
            ]
            return rows, n, j["state"]

    def relay(self, j, events):
        with self.tx(True) as c:
            cur = lookup(c, j["id"])
            demand(
                cur["generation"] == j["generation"] and cur["state"] not in FINAL,
                "STALE_GENERATION",
            )
            for e in events:
                if e["type"] in (
                    "initialize",
                    "handoff",
                    "response",
                    "task_resolved",
                    "tool_started",
                    "tool_result",
                    "checkpoint",
                    "final_validation",
                    "approval_created",
                    "decision",
                    "operation_commit",
                ):
                    tool = e["payload"].get("tool", "")
                    from ..registry import TOOLS

                    name = e["type"] + (" · " + tool if tool in TOOLS else "")
                    event(c, j["id"], "node", name, str(e["seq"]))

    def finish(self, j, state, outcome=None, code=None, a=None):
        with self.tx(True) as c:
            cur = lookup(c, j["id"])
            demand(cur["generation"] == j["generation"], "STALE_GENERATION")
            if state != "RECOVERY_REQUIRED":
                check(cur)
                demand(cur["seal"] == j["seal"], "BINDING_MISMATCH")
            if cur["state"] == "CANCEL_REQUESTED" and state not in (
                "CANCELLED",
                "RECOVERY_REQUIRED",
                "SUCCEEDED",
            ):
                return
            if state == "WAITING_APPROVAL":
                if a is None:
                    raise Problem(409, "NO_DRAFT")
                c.execute(
                    "update jobs set op=?,draft=?,expires=? where id=?",
                    (a["approval_id"], a["draft_digest"], a["expires"], j["id"]),
                )
            if state == "SUCCEEDED" and outcome == "COMPLETED":
                if a is None:
                    raise Problem(409, "BAD_RECEIPT")
                demand(
                    a
                    and a["receipt"]
                    and a["receipt"]["op"] == cur["op"]
                    and a["receipt"]["draft"] == cur["draft"],
                    "BAD_RECEIPT",
                )
                c.execute(
                    "insert into projections values(?,?,?)",
                    (j["id"], cur["op"], digest(a["receipt"])),
                )
            change(c, cur, state, outcome, code)
