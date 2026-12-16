if not __debug__:
    raise RuntimeError("OPTIMIZED_MODE_UNSUPPORTED")
import os
import sys
import sqlite3
import time
import uuid
import json
import subprocess
import secrets
import socket
import contextlib
from pathlib import Path
import httpx
from research_agent.service.repository import Board
from research_agent.contracts import dump, digest, strict

RUN = "/api/v1/runs"
POISSON = "Poisson P015 P031 P063 P127 v1 收敛阶研究报告"
COMPARE = "比较 R001 R002 v1 误差和耗时"
QA = "Poisson 方程的收敛阶是多少"


def sql(p, q, *args):
    with contextlib.closing(
        sqlite3.connect(Path(p).resolve().as_uri() + "?mode=ro", uri=True)
    ) as c:
        return c.execute(q, args).fetchall()


def save(p, x):
    with open(p, "a", encoding="utf8") as f:
        f.write(dump(x) + "\n")


def mock(root, hook):
    from research_agent.tasks import scripted
    from research_agent.registry import pending
    from research_agent.evidence import message, intents
    from research_agent.service.journal import MODEL

    def respond(req):
        assert "Authorization" not in req.headers
        body = strict(req.content)
        m = body["messages"]
        save(
            root / "sends.jsonl",
            dict(body=digest(body), pid=os.getpid(), when=time.time()),
        )
        hook("sent")
        task = scripted(m[1]["content"])

        def say(x):
            return dict(role="assistant", content=dump(x))

        if "tools" not in body and len(m) == 2:
            msg = say(task)
        else:
            args = [i for a in m if a["role"] == "assistant" for i in intents(a)]
            rows = [
                strict(a["content"]) | dict(intent=arg)
                for a, arg in zip(
                    (e for e in m if e["role"] == "tool"), args, strict=True
                )
            ]
            if "tools" in body:
                batch = pending(task, rows, sum(e["role"] == "assistant" for e in m))
                msg = message(
                    [("opaque." + secrets.token_hex(6), k, v) for k, v in batch]
                )
            else:
                hit = next(
                    (x for a in rows for x in a["data"].get("hits", []) if x["match"]),
                    None,
                )
                msg = say(
                    dict(
                        status="answer",
                        refs=[r["execution_id"] for r in rows],
                        citation=hit["id"] if hit else None,
                    )
                )
        usage = dict(
            prompt_tokens=100,
            completion_tokens=28,
            prompt_cache_hit_tokens=20,
            prompt_cache_miss_tokens=80,
            total_tokens=128,
        )
        return httpx.Response(
            200,
            json=dict(
                model=MODEL,
                usage=usage,
                choices=[
                    dict(
                        index=0,
                        message=msg,
                        finish_reason="tool_calls" if "tool_calls" in msg else "stop",
                    )
                ],
            ),
        )

    return httpx.MockTransport(respond)


def serve():
    import uvicorn
    from research_agent.service.app import create

    root = Path(sys.argv[1])
    port = int(sys.argv[2])
    opts = json.loads(sys.argv[3])
    window = opts.pop("window", "")

    def fault(w):
        if w == window and not (root / "hit").exists():
            (root / "hit").write_text(w)
            os._exit(71)

    if opts.get("mode") == "MOCK_HTTP":
        opts["transport"] = mock(root, fault)
    server = create(root, hook=fault, **opts)
    uvicorn.run(
        server,
        host="127.0.0.1",
        port=port,
        access_log=False,
        log_level="warning",
        proxy_headers=False,
        timeout_graceful_shutdown=3,
    )


class Host:
    def __init__(self, root, port=None, **opts):
        self.root = Path(root).resolve()
        self.board = Board(self.root)
        self.opts = opts
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.port = port or sock.getsockname()[1]
        self.url = "http://127.0.0.1:" + str(self.port)
        self.tokens = {u: self.board.issue(u) for u in "AB"}

    def client(self, u="A"):
        return httpx.Client(
            base_url=self.url,
            trust_env=False,
            headers={"Authorization": "Bearer " + self.tokens[u]},
            timeout=30,
            limits=httpx.Limits(max_connections=40),
        )

    def __enter__(self):
        self.a = self.client()
        self.b = self.client("B")
        with (self.root / "server.log").open("ab") as f:
            self.p = subprocess.Popen(
                [
                    os.environ.get("SRA_SERVICE_PYTHON", sys.executable),
                    "-B",
                    "-m",
                    "integration.host",
                    str(self.root),
                    str(self.port),
                    dump(self.opts),
                ],
                stdout=f,
                stderr=subprocess.STDOUT,
            )
        for _ in range(1000):
            if self.p.poll() is not None:
                break
            try:
                if self.a.get("/health/ready", timeout=1).status_code == 200:
                    return self
            except httpx.HTTPError:
                pass
            time.sleep(0.07)
        self.__exit__(None, None, None)
        raise RuntimeError(
            (self.root / "server.log").read_text(encoding="utf8", errors="ignore")[
                -1200:
            ]
        )

    def __exit__(self, *unused):
        self.a.close()
        self.b.close()
        if self.p.poll() is None:
            self.p.terminate()
        self.p.wait(10)
        save(
            self.root / "process.jsonl",
            dict(
                pid=self.p.pid,
                exit=self.p.returncode,
                port=self.port,
                options=self.opts,
            ),
        )


def submit(c, q=POISSON, key=None, intent=None, method="bm25"):
    r = c.post(
        RUN,
        json=dict(
            question=q,
            intent=intent or ("report" if "报告" in q else "read"),
            retrieval=method,
        ),
        headers={"Idempotency-Key": key or uuid.uuid4().hex},
    )
    assert r.status_code == 202, (r.status_code, r.text)
    assert r.json()["location"] == r.headers["location"] == RUN + "/" + r.json()["id"]
    return r.headers["location"]


def wait(c, path, target=None, timeout=38):
    start = time.monotonic()
    while time.monotonic() - start < timeout:
        r = c.get(path)
        assert r.status_code == 200, (r.status_code, r.text)
        j = r.json()
        if (
            j["state"] == target
            or j["state"] not in ("QUEUED", "RUNNING", "CANCEL_REQUESTED")
            and target != "EXPIRED"
        ):
            assert not target or j["state"] == target, j
            return j
        time.sleep(0.05)
    raise TimeoutError(j)


def decision(c, path, choice="approve"):
    r = c.get(path + "/draft")
    assert r.status_code == 200, r.text
    return {k: r.json()[k] for k in ("approval_id", "draft_digest")} | dict(
        decision=choice
    )


if __name__ == "__main__":
    serve()
