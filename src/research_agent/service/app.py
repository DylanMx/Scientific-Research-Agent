"""HTTP is a projection of committed state, never a tool executor."""

import asyncio
import contextlib
import json
import sqlite3
import uuid
import time
import re
import collections
import logging
from pathlib import Path
from typing import Literal, Annotated
from fastapi import FastAPI, Request, Depends, Header, Response, Query
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.exceptions import RequestValidationError
from fastapi.security import HTTPBearer
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Scope, Receive, Send
from pydantic import Field, ValidationError
from ..contracts import Schema, strict, Error, dump, sha
from ..tasks import TaskInput, accepts, Filters
from ..reporting import render
from .repository import Problem, demand, check, FINAL
from .worker import Supervisor

WEB = Path(__file__).resolve().parent.parent / "web"
API = "/api/v1"
RUN = API + "/runs"
auth = HTTPBearer(auto_error=False)
log = logging.getLogger("research.http")


class Input(TaskInput):
    intent: Literal["read", "report"] = "read"
    retrieval: Literal["bm25", "rrf", "dense"] = "bm25"


class Approval(Schema):
    approval_id: str = Field(pattern="^[0-9a-f]{64}$")
    draft_digest: str = Field(pattern="^[0-9a-f]{64}$")
    decision: Literal["approve", "reject"]


class Accepted(Schema):
    id: str
    location: str


class View(Schema):
    id: str
    state: str
    question: str
    intent: str
    retrieval: str
    outcome: str | None
    code: str | None
    created: float
    updated: float
    cursor: int
    actions: list[str]
    result: dict | None = None


class Event(Schema):
    seq: int
    kind: Literal["node", "state", "terminal"]
    detail: str
    at: float


class Page(Schema):
    items: list[Event]
    cursor: int


class Issue(Schema):
    code: str
    message: str
    request_id: str


class Draft(Schema):
    approval_id: str
    draft_digest: str
    expires: float
    content: dict


class Runs(Schema):
    items: list[View]
    next: str | None


class OK(Schema):
    accepted: bool


def error(r, status, code, headers=None):
    heads = dict(headers or {})
    if status == 401:
        heads["WWW-Authenticate"] = "Bearer"
    return JSONResponse(
        Issue(
            code=code,
            message="请求未完成，请核对状态与参数",
            request_id=r.state.request_id,
        ).model_dump(),
        status,
        heads,
    )


def frame(e):
    data = Event.model_validate(e)
    return f"id: {data.seq}\nevent: {data.kind}\ndata: {dump(e)}\n\n".encode()


class Edge:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        self.used = collections.deque()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        r = Request(scope, receive)
        rid = uuid.uuid4().hex
        r.state.request_id = rid
        start = time.monotonic()
        opened = False

        async def safe(m):
            nonlocal opened
            if m["type"] == "http.response.start":
                opened = True
                headers = {
                    "X-Request-ID": rid,
                    "X-Content-Type-Options": "nosniff",
                    "Referrer-Policy": "no-referrer",
                    "X-Frame-Options": "DENY",
                    "Content-Security-Policy": "default-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
                    "Cache-Control": "no-store",
                }
                m["headers"] += [
                    (k.lower().encode(), v.encode()) for k, v in headers.items()
                ]
                log.info(
                    dump(
                        dict(
                            request=rid,
                            status=m["status"],
                            elapsed_ms=round(1000 * (time.monotonic() - start), 2),
                            route=getattr(scope.get("route"), "path", "edge"),
                        )
                    )
                )
            await send(m)

        try:
            for k in (
                "authorization",
                "host",
                "idempotency-key",
                "last-event-id",
                "origin",
                "content-type",
                "content-length",
            ):
                demand(len(r.headers.getlist(k)) <= 1, "AMBIGUOUS_HEADER", 400)
            host = r.headers.get("host", "")
            demand(
                re.fullmatch(r"(?:127\.0\.0\.1|localhost)(?::[0-9]{1,5})?", host)
                and r.headers.get("origin", "http://" + host) == "http://" + host,
                "ORIGIN",
                403,
            )
            demand(
                len(r.query_params) == len(r.query_params.multi_items())
                and len(scope["query_string"]) <= 2048,
                "QUERY",
                400,
            )
            while self.used and self.used[0] < start - 10:
                self.used.popleft()
            demand(len(self.used) < 1800, "RATE_LIMIT", 429)
            self.used.append(start)
            if r.method == "POST":
                raw = bytearray()
                async for block in r.stream():
                    raw.extend(block)
                    demand(len(raw) <= 8192, "TOO_LARGE", 413)
                if raw or not r.url.path.endswith(("/cancel", "/resume")):
                    demand(
                        r.headers.get("content-type", "").split(";")[0].lower().strip()
                        == "application/json",
                        "MEDIA",
                        415,
                    )
                    try:
                        obj = strict(bytes(raw), 8192)
                    except Error as exc:
                        raise Problem(400, str(exc)) from None
                    if r.url.path.endswith(("/cancel", "/resume")):
                        demand(obj == {}, "UNEXPECTED_BODY", 422)

                async def replay():
                    return {
                        "type": "http.request",
                        "body": bytes(raw),
                        "more_body": False,
                    }

                receive = replay
            await self.app(scope, receive, safe)
        except Exception as exc:
            if opened:
                return
            status, code = (
                (exc.status, exc.code)
                if isinstance(exc, Problem)
                else (500, "INTERNAL")
            )
            await error(r, status, code)(scope, receive, safe)


def create(root, **options):
    s = Supervisor(root, **options)
    b = s.board

    @contextlib.asynccontextmanager
    async def life(app):
        s.start()
        try:
            yield
        finally:
            s.close()

    api = FastAPI(
        title="Scientific Research Agent",
        version="1.0.0-rc.2",
        lifespan=life,
        docs_url=None,
        redoc_url=None,
    )
    api.state.supervisor = s

    def build_edge(app: ASGIApp, /, *args, **kwargs) -> ASGIApp:
        if args or kwargs:
            raise TypeError("no edge options")
        return Edge(app)

    api.add_middleware(build_edge)

    @api.exception_handler(Problem)
    async def problem(r, e):
        return error(r, e.status, e.code)

    @api.exception_handler(HTTPException)
    async def http(r, e):
        return error(r, e.status_code, "HTTP_" + str(e.status_code), e.headers)

    @api.exception_handler(RequestValidationError)
    @api.exception_handler(ValidationError)
    async def bad(r, e):
        return error(r, 422, "INVALID_FIELDS")

    @api.exception_handler(Error)
    async def conflict(r, e):
        return error(r, 409, "VERIFICATION_FAILED")

    @api.exception_handler(sqlite3.OperationalError)
    async def busy(r, e):
        return error(r, 503, "STORE_UNAVAILABLE")

    def actor(r: Request, credential=Depends(auth)):
        demand(
            credential and credential.scheme.lower() == "bearer", "AUTH_REQUIRED", 401
        )
        r.state.token = credential.credentials
        return b.user(credential.credentials)

    def job(i: str, u=Depends(actor)):
        return b.get(i, u)

    def view(j, detail=True):
        body = json.loads(j["body"])
        state = j["state"]
        result = None
        actions = []
        if state not in FINAL and state != "RECOVERY_REQUIRED":
            actions = ["cancel"]
        if state == "WAITING_APPROVAL":
            actions += ["approval"]
        if state == "RECOVERY_REQUIRED" and j["code"] == "INTERRUPTED":
            actions = ["resume"]
        if detail and state == "SUCCEEDED":
            a = s.app(j)
            x = s.validate(a, j)
            a.replay(j["run"])
            demand(x["status"] == j["outcome"], "OUTCOME")
            if j["outcome"] == "COMPLETED":
                actions = ["report"]
                result = s.report(j)
            else:
                result = x["output"]
        n = b.history(j["id"], j["owner"])[1]
        return View(
            id=j["id"],
            state=state,
            created=j["created"],
            updated=j["updated"],
            cursor=n,
            actions=actions,
            outcome=j["outcome"],
            code=j["code"],
            result=result,
            **body,
        )

    @api.get("/health/live")
    def live():
        return {"alive": True}

    @api.get("/health/ready")
    def ready():
        demand(s.ready and s.thread.is_alive(), "NOT_READY", 503)
        return dict(
            ready=True,
            mode=s.mode,
            retrieval=list(s.index),
            active=s.active,
            peak=s.peak,
        )

    @api.get(API + "/capabilities")
    def capabilities(u=Depends(actor)):
        return dict(
            owner=u,
            mode=s.mode,
            retrieval=list(s.index),
            queue=b.limit,
            workers=1,
            schema="research/4",
            policy="policy/4",
            ttl=s.ttl,
            stream="node",
            billing="disabled" if s.mode != "LIVE" else "metered",
        )

    @api.post(RUN, status_code=202, response_model=Accepted)
    def create_run(
        body: Input,
        response: Response,
        idempotency_key: Annotated[str, Header()],
        u=Depends(actor),
    ):
        if s.journal and s.journal.blocked():
            with b.tx() as db:
                demand(
                    db.execute(
                        "select 1 from jobs where owner=? and key=?",
                        (u, idempotency_key),
                    ).fetchone(),
                    "UNKNOWN_CHARGE",
                )
        demand(accepts(body.question, body.intent), "INTENT_CONFLICT", 422)
        if s.mode == "LIVE":
            demand(body.retrieval == "rrf", "REAL_RAG_REQUIRED", 422)
            if s.journal is None:
                raise Problem(503, "JOURNAL_REQUIRED")
            s.journal.permit(u, body.question, s.batch)
        i = b.accept(u, idempotency_key, body.model_dump(), s.config(body.retrieval))
        loc = RUN + "/" + i
        response.headers["Location"] = loc
        return Accepted(id=i, location=loc)

    @api.get(RUN, response_model=Runs)
    def listing(
        after: str | None = None, limit: int = Query(16, ge=1, le=40), u=Depends(actor)
    ):
        stamp = 1e14 if not after else b.get(after, u)["created"]
        with b.tx() as c:
            rows = c.execute(
                "select * from jobs where owner=? and (created,id)<(?,?) order by created desc,id desc limit ?",
                (u, stamp, after or "", limit + 1),
            ).fetchall()
        return Runs(
            items=[view(dict(j), False) for j in rows[:limit]],
            next=rows[limit - 1]["id"] if len(rows) > limit else None,
        )

    @api.get(RUN + "/{i}", response_model=View)
    def status(j=Depends(job)):
        return view(j)

    @api.get(RUN + "/{i}/history", response_model=Page)
    def history(after: int = Query(0, ge=0, le=100000), j=Depends(job)):
        rows, n, _ = b.history(j["id"], j["owner"], after)
        return Page(items=[Event.model_validate(x) for x in rows], cursor=n)

    @api.post(RUN + "/{i}/cancel", response_model=OK)
    def cancel(j=Depends(job)):
        b.command(j["id"], j["owner"], "cancel")
        return OK(accepted=True)

    @api.post(RUN + "/{i}/resume", response_model=OK)
    def resume(j=Depends(job)):
        b.command(j["id"], j["owner"], "resume")
        return OK(accepted=True)

    @api.get(RUN + "/{i}/draft", response_model=Draft)
    def draft(j=Depends(job)):
        return Draft(
            content=s.draft(j),
            approval_id=j["op"],
            draft_digest=j["draft"],
            expires=j["expires"],
        )

    @api.post(RUN + "/{i}/approval", response_model=OK)
    def approve(cmd: Approval, j=Depends(job)):
        if j["state"] == "WAITING_APPROVAL":
            s.draft(j)
        b.command(j["id"], j["owner"], "approval", cmd)
        return OK(accepted=True)

    @api.get(RUN + "/{i}/report")
    def report(j=Depends(job)) -> dict:
        return s.report(j)

    @api.get(RUN + "/{i}/report/export")
    def export(format: Literal["json", "md", "html"], j=Depends(job)):
        raw = render(s.report(j), format).encode()
        demand(len(raw) < 524288, "EXPORT_LIMIT")
        return Response(
            raw,
            media_type={
                "json": "application/json",
                "md": "text/markdown",
                "html": "text/html",
            }[format],
            headers={
                "Content-Disposition": 'attachment; filename="research-'
                + j["id"]
                + "."
                + format
                + '"',
                "X-Content-SHA256": sha(raw),
            },
        )

    @api.get(RUN + "/{i}/sources/{ref}")
    def source(ref: str, j=Depends(job)) -> dict:
        a = s.app(j)
        s.validate(a, j)
        return a.source(j["run"], ref)

    @api.get(RUN + "/{i}/accounting")
    def counts(j=Depends(job)) -> dict:
        check(j)
        if s.journal:
            return s.journal.summary(j["run"])
        return dict(
            mode=s.mode, paid_posts=0, known_e8=0, held_e8=0, unknown=0, tokens=0
        )

    @api.get(RUN + "/{i}/replay")
    def replay(j=Depends(job)) -> dict:
        a = s.app(j)
        s.validate(a, j)
        out = a.replay(j["run"])
        return {
            k: out[k]
            for k in (
                "schema",
                "status",
                "attempts",
                "received",
                "tools",
                "delivered",
                "terminal",
                "effects",
                "paid_posts",
            )
        }

    @api.get(API + "/experiments")
    def experiments(
        version: Literal["v1", "v2"],
        filters: str | None = None,
        limit: int = Query(6, ge=1, le=12),
        offset: int = Query(0, ge=0, le=500),
        u=Depends(actor),
    ) -> dict:
        if filters:
            return s.library.page(
                version,
                Filters.model_validate(strict(filters)).model_dump(exclude_none=True),
                limit,
                offset,
            )
        return dict(
            records=s.library.query(version, limit=limit, offset=offset), offset=offset
        )

    subscriptions = set()

    @api.get(
        RUN + "/{i}/events",
        response_class=StreamingResponse,
        responses={200: {"content": {"text/event-stream": {}}}},
    )
    async def events(
        r: Request,
        after: int | None = Query(None, ge=0, le=100000),
        last_event_id: Annotated[str | None, Header()] = None,
        j=Depends(job),
    ):
        if last_event_id is not None:
            demand(
                re.fullmatch("[0-9]{1,6}", last_event_id)
                and after in (None, int(last_event_id)),
                "CURSOR_CONFLICT",
            )
        cursor = int(last_event_id or after or 0)
        i = j["id"]
        user = j["owner"]
        token = r.state.token
        await asyncio.to_thread(b.history, i, user, cursor)
        demand(len(subscriptions) < 8, "STREAM_LIMIT", 429)
        sub = uuid.uuid4().hex
        subscriptions.add(sub)

        async def stream(pos):
            heartbeat = time.monotonic()
            try:
                while True:
                    if await asyncio.to_thread(b.user, token) != user:
                        return
                    rows, n, state = await asyncio.to_thread(b.history, i, user, pos)
                    for x in rows:
                        yield frame(x)
                        pos = x["seq"]
                    if pos == n and state in FINAL | {
                        "WAITING_APPROVAL",
                        "RECOVERY_REQUIRED",
                    }:
                        return
                    if not rows:
                        if time.monotonic() - heartbeat > 0.7:
                            yield b": keepalive\n\n"
                            heartbeat = time.monotonic()
                        await asyncio.sleep(0.07)
            except (Problem, sqlite3.Error):
                return
            finally:
                subscriptions.discard(sub)

        from starlette.background import BackgroundTask

        return StreamingResponse(
            stream(cursor),
            media_type="text/event-stream",
            headers={"X-Accel-Buffering": "no"},
            background=BackgroundTask(subscriptions.discard, sub),
        )

    @api.get("/", include_in_schema=False)
    def home():
        return Response((WEB / "index.html").read_bytes(), media_type="text/html")

    @api.get("/assets/{file}", include_in_schema=False)
    def assets(file: Literal["app.js", "style.css"]):
        return Response(
            (WEB / file).read_bytes(),
            media_type="text/css" if file.endswith("css") else "text/javascript",
        )

    return api
