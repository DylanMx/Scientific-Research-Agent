"""Write-ahead call journal. A lost owner never releases a potentially billed call."""

import time
import os
import sqlite3
import json
import contextlib
from pathlib import Path
import httpx
from ..contracts import require, dump, digest, strict, Error
from ..gateway import decode

MODEL = "deepseek-flash"
HOST = "https://api.deepseek.com/chat/completions"
BATCH = {"L6": 32, "L7-D": 64, "L7-H": 192, "L7-B": 32}
RATES = (4, 200, 800)  # integer 1e-8 CNY per token
CAP = 2_000_000_000
MAXIN = 1_048_576  # use entire advertised context for a single reservation
LIVE_ROOT=Path(__file__).resolve().parents[4]/'artifacts'/'portfolio_rc2_private'/'paid'
def science_hash():
    from hashlib import sha256
    return digest({p.as_posix():sha256(p.read_bytes()).hexdigest() for p in sorted(Path("data").rglob("*"))if p.is_file()})
PRICE = digest(
    [
        HOST,
        MODEL,
        "DeepSeek-V4.1-Flash-1214",
        "2026-12-14",
        "CNY",
        RATES,
        MAXIN,
        BATCH,
        "SRA-RC2-LIVE-2026-12",
        CAP,
    ]
)
SCOPE = "SRA-RC2-LIVE-2026-12"


def cost(usage, output):
    fields = "prompt_tokens completion_tokens total_tokens prompt_cache_hit_tokens prompt_cache_miss_tokens".split()
    require(
        isinstance(usage, dict)
        and all(type(usage.get(k)) is int and usage[k] >= 0 for k in fields),
        "USAGE_UNKNOWN",
    )
    p, c, t, h, m = [usage[k] for k in fields]
    require(
        0 < p <= MAXIN and 0 < c <= output and p + c == t and h + m == p,
        "USAGE_UNKNOWN",
    )
    return sum(x * y for x, y in zip((h, m, c), RATES))


def reservation(body):
    require(
        body["model"] == MODEL
        and body.get("thinking") == {"type": "disabled"}
        and body.get("stream") is False,
        "MODEL_MISMATCH",
    )
    require(
        type(body["max_tokens"]) is int
        and 1 <= body["max_tokens"] <= 1024
        and len(dump(body).encode()) <= 49152,
        "CONTEXT_LIMIT",
    )
    return MAXIN * RATES[1] + body["max_tokens"] * RATES[2]


def contract_hash():
    root = Path(__file__).resolve().parents[1]
    return digest(
        {
            p.relative_to(root).as_posix(): digest(p.read_text(encoding="utf8"))
            for p in sorted(root.rglob("*.py"))
        }
    )


class Journal:
    def __init__(
        self,
        path,
        mode,
        *,
        transport=None,
        approval=None,
        archive=None,
        hooks=lambda k: None,
    ):
        self.path = Path(path)
        self.mode = mode
        self.transport = transport
        self.approval = approval
        self.archive = archive or {}
        self.hook = hooks
        require(mode in ("MOCK_HTTP", "REPLAY", "LIVE"), "MODE")
        require(
            (mode == "MOCK_HTTP" and isinstance(transport, httpx.MockTransport))
            or (mode != "MOCK_HTTP" and transport is None),
            "MOCK_ONLY",
        )
        self.build = contract_hash()
        self.identity = digest([SCOPE, mode, PRICE, self.build])
        if mode == "LIVE":
            require(Path(__file__).resolve().parents[3].name=="portfolio_rc2","LIVE_DISABLED")
            require(self.path.resolve()==LIVE_ROOT/'journal.db' and self.path.is_file() and not self.path.is_symlink() and self.approval==LIVE_ROOT/'approval.json',"LIVE_DISABLED")
            self.permit()
            with self.tx()as existing:
                self.check(existing)
        with self.tx() as c:
            c.execute(
                "CREATE TABLE IF NOT EXISTS control(id INTEGER PRIMARY KEY CHECK(id=1),identity TEXT,closed INTEGER)"
            )
            c.execute("INSERT OR IGNORE INTO control VALUES(1,?,0)", (self.identity,))
            c.execute(
                """CREATE TABLE IF NOT EXISTS calls(run TEXT,step TEXT,logical TEXT UNIQUE,body TEXT,mode TEXT,batch TEXT,status TEXT,held INTEGER,known INTEGER,usage TEXT,reply TEXT,sha TEXT,started REAL,settled REAL,PRIMARY KEY(run,step))"""
            )
            c.execute("CREATE TABLE IF NOT EXISTS egress(logical TEXT PRIMARY KEY,audit TEXT NOT NULL)")
            self.check(c)

    def permit(self, owner=None, q=None, batch=None):
        require(
            self.approval is not None
            and not self.approval.is_symlink()
            and self.approval.is_file()
            and not (self.path.parent / "STOP").exists(),
            "LIVE_DISABLED",
        )
        if self.approval is None:
            raise Error("LIVE_DISABLED")
        a = strict(self.approval.read_bytes())
        require(
            a.get("scope") == SCOPE
            and a.get("identity") == self.identity
            and a.get("approved") is True
            and a.get("previous_unknown_acknowledged") is True
            and type(a.get("max_attempts")) is int and 0<a["max_attempts"]<=320
            and a.get("science")==science_hash()
            and a.get("checked") == time.strftime("%Y-%m-%d",time.gmtime())
            and a.get("revision") == "DeepSeek-V4.1-Flash-1214"
            and a.get("platform_clear") is True and a.get("reviewed") is True
            and 0<a.get("batch_cap_e8",0)<=CAP
            and a.get("issued",0)<=time.time()<a.get("issued",0)+86400
            and a.get("cap_e8") == CAP
            and a.get("price") == PRICE
            and a.get("expires", 0) > time.time()
            and a.get("root") == digest(str(self.path.resolve())),
            "LIVE_DISABLED",
        )
        if owner:
            require(
                owner == a["owner"]
                and batch==a.get("batch") in BATCH
                and digest(q) in a["egress"][batch],
                "EGRESS_DENIED",
            )
        return a

    @contextlib.contextmanager
    def tx(self):
        with contextlib.closing(sqlite3.connect(self.path.resolve().as_uri()+"?mode=rw" if self.mode=="LIVE"else self.path,uri=self.mode=="LIVE",timeout=3)) as c, c:
            c.row_factory = sqlite3.Row
            c.execute("pragma synchronous=FULL")
            c.execute("BEGIN IMMEDIATE")
            yield c

    def check(self, c):
        require(
            c.execute("select identity from control where id=1").fetchone()[0]
            == self.identity,
            "RATE_MISMATCH",
        )

    def summary(self, run):
        with self.tx() as c:
            self.check(c)
            r = dict(
                c.execute(
                    """select count(*) attempts, coalesce(sum(known),0) known_e8,coalesce(sum(held),0) held_e8,coalesce(sum(status!='SETTLED'),0) unknown,
   coalesce(sum(json_extract(usage,'$.total_tokens')),0) tokens,coalesce(sum(json_extract(usage,'$.prompt_cache_hit_tokens')),0) hits from calls where run=?""",
                    (run,),
                ).fetchone()
            )
        return dict(
            mode=self.mode,
            paid_posts=r["attempts"] if self.mode == "LIVE" else 0,
            cap_e8=CAP,
            bill_verified=False,
            **r,
        )

    def blocked(self, run=None):
        with self.tx() as c:
            self.check(c)
            return bool(
                c.execute(
                    "SELECT 1 FROM calls WHERE (status!='SETTLED' OR reply IS NULL) AND (? IS NULL OR run=?)",
                    (run, run),
                ).fetchone()
            )

    def reserve(self, run, step, logical, body, batch):
        hold = reservation(body)
        h = digest(body)
        with self.tx() as c:
            self.check(c)
            row = c.execute(
                "select * from calls where run=? and step=?", (run, step)
            ).fetchone()
            if row:
                require(
                    row["logical"] == logical and row["body"] == h, "RECOVERY_REQUIRED"
                )
                require(row["status"] == "SETTLED", "UNKNOWN_CHARGE")
                require(
                    row["reply"] and row["sha"] == digest(row["reply"]),
                    "JOURNAL_INCOMPLETE",
                )
                reply = strict(row["reply"], 131072)
                require(
                    row["usage"] == dump(reply["usage"])
                    and cost(reply["usage"], body["max_tokens"]) == row["known"],
                    "JOURNAL_INCOMPLETE",
                )
                return reply
            require(
                not c.execute("select closed from control").fetchone()[0],
                "SCOPE_CLOSED",
            )
            require(
                not c.execute(
                    "select 1 from calls where status!='SETTLED' or reply is null"
                ).fetchone(),
                "UNKNOWN_CHARGE",
            )
            count, amount, n = c.execute(
                "select count(*),coalesce(sum(known+held),0),coalesce(sum(batch=?),0) from calls",
                (batch,),
            ).fetchone()
            if self.mode=="LIVE":
                permit=self.permit()
                require(batch==permit["batch"] and n<permit["batch_attempts"] and count<permit["max_attempts"] and amount+hold<=permit["batch_cap_e8"],"BUDGET_EXHAUSTED")
            require(
                batch in BATCH
                and n < BATCH[batch]
                and count < 320
                and amount + hold <= CAP,
                "BUDGET_EXHAUSTED",
            )
            c.execute(
                "insert into calls values(?,?,?,?,?,?,'POSSIBLY_SENT',?,0,null,null,null,?,null)",
                (run, step, logical, h, self.mode, batch, hold, time.time()),
            )

    def bind(self, j, batch="L6"):
        return Bound(self, j, batch)


class Bound:
    def __init__(self, db, j, batch):
        self.db = db
        self.j = j
        self.mode = db.mode
        self.batch = batch
        self.initial=digest(dict(j))
        self.engine=None
        self.audits=[]
    def attach(self,engine):
        self.engine=engine
    def logical(self,step,method):
        j=self.j
        return digest([j["owner"],j["id"],j["run"],j["thread"],step,method,j["config"],self.batch,self.db.identity])

    def summary(self, run):
        return self.db.summary(run)

    async def generate_turn(self, body, run, step, batch, method, timeout):
        db, j = self.db, self.j
        require(run == j["run"] == j["thread"] and timeout > 0, "BINDING_MISMATCH")
        logical = self.logical(step,method)
        body = strict(dump(body),49152)
        if self.mode=="LIVE" or (self.mode=="MOCK_HTTP" and self.engine and self.engine.reg.remote):
            from .egress import validate_egress
            self.audits.append(validate_egress(self,body,step,method))
        key = digest([db.build, PRICE, digest(body)])
        if self.mode == "REPLAY":
            require(
                key in db.archive
                and db.archive[key]["body"] == digest(body)
                and db.archive[key]["sha"] == digest(db.archive[key]["reply"]),
                "REPLAY_MISMATCH",
            )
            return decode(strict(db.archive[key]["reply"], 131072))
        headers = {"Content-Type": "application/json"}
        if self.mode == "LIVE":
            q = json.loads(j["body"])["question"]
            a=db.permit(j["owner"], q, self.batch)
            require(a["snapshot"]==self.engine.reg.rag.snapshot and a["build"]==contract_hash() and a["plan"][digest(q)][method]>int(step),"EGRESS_DENIED")
            if self.batch=='L6':
                with contextlib.closing(sqlite3.connect(LIVE_ROOT/'service.db'))as c:
                    stored=c.execute('select jobs.owner,jobs.body,jobs.config,run,thread from jobs join bindings using(id) join principals on jobs.owner=principals.name where jobs.id=? and revoked=0 and principals.expires>? and jobs.state="RUNNING"',(j["id"],time.time())).fetchone()
                    require(stored==tuple(j[x]for x in ('owner','body','config','run','thread')) and method=='B3' and json.loads(j["body"])["retrieval"]=='rrf',"EGRESS_DENIED")
            require(os.environ.get("DEEPSEEK_API_KEY"), "LIVE_DISABLED")
            headers["Authorization"] = "Bearer " + os.environ["DEEPSEEK_API_KEY"]
            require(
                any(m["role"] == "user" and m["content"] == q for m in body["messages"])
                and all(t["type"] == "function" for t in body.get("tools", [])),
                "EGRESS_DENIED",
            )
        db.hook("before_reserve")
        previous = db.reserve(run, step, logical, body, self.batch)
        if previous:
            return decode(previous)
        try:
            if self.audits:
                with db.tx()as c:
                    db.check(c)
                    c.execute("INSERT INTO egress VALUES (?,?)",(logical,dump(self.audits[-1])))
            db.hook("reserved")
            if self.mode=="LIVE":
                require(a==db.permit(j["owner"],q,self.batch),"REVOKED")
                require(a["build"]==contract_hash() and a["snapshot"]==self.engine.reg.rag.snapshot,"REVOKED")
            if self.audits:
                require(self.audits[-1]==validate_egress(self,body,step,method),"EGRESS_DENIED")
            async with httpx.AsyncClient(
                trust_env=False,
                transport=db.transport,
                follow_redirects=False,
                timeout=timeout,
            ) as client:
                resp = await client.post(
                    HOST, headers=headers, content=dump(body).encode()
                )
            db.hook("received")
            require(resp.status_code == 200, "HTTP_FAILURE")
            raw = resp.content.decode("utf8")
            reply = strict(raw, 131072)
            require(reply.get("model") == MODEL, "MODEL_MISMATCH")
            amount = cost(reply.get("usage"), body["max_tokens"])
            with db.tx() as c:
                db.check(c)
                result = c.execute(
                    "update calls set status='SETTLED',held=0,known=?,usage=?,reply=?,sha=?,settled=? where logical=? and status='POSSIBLY_SENT' and held>=?",
                    (
                        amount,
                        dump(reply["usage"]),
                        raw,
                        digest(raw),
                        time.time(),
                        logical,
                        amount,
                    ),
                )
                require(result.rowcount == 1, "UNKNOWN_CHARGE")
        except BaseException:
            with db.tx() as c:
                c.execute(
                    "update calls set status='UNKNOWN_CHARGE' where logical=? and status='POSSIBLY_SENT'",
                    (logical,),
                )
            raise Error("UNKNOWN_CHARGE") from None
        db.hook("settled")
        if self.mode=="LIVE" and self.batch=="L6" and step=="0" and a.get("exit_after_settlement_for")==digest(q) and json.loads(j["body"])["intent"]=="report":
            # Only for the operator-approved recovery demonstration. Reuse returns above.
            os._exit(71)
        return decode(reply)
