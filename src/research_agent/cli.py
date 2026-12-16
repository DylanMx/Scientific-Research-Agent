"""Default execution is offline. All public commands return a single JSON object."""

import argparse
import asyncio
import json
import sys
from pathlib import Path
from .contracts import require, dump
from .application import ApplicationService
from .runtime import Engine, ManualRuntime, error_code
from .graph import GraphRuntime
from .science import Library
from .rag import build, lexical
from .gateway import Gateway


def parser():
    p = argparse.ArgumentParser(prog="research-agent")
    p.add_argument("--local-db", type=Path, default=Path("artifacts/local"))
    commands = p.add_subparsers(dest="cmd", required=True)
    for k in ["init-data", "build-index", "show-config", "list"]:
        commands.add_parser(k)
    c = commands.add_parser("query-experiments")
    c.add_argument("--dataset-version", required=True, choices=("v1", "v2"))
    c.add_argument("--case")
    c.add_argument("--record")
    c.add_argument("--method")
    c.add_argument("--seed", type=int)
    c.add_argument("--geometry")
    c.add_argument("--degree", type=int)
    c.add_argument("--amplitude", type=float)
    c.add_argument("--n", type=int)
    c.add_argument("--limit", type=int, default=10)
    c.add_argument("--offset", type=int, default=0)
    for k in ["ask", "start"]:
        c = commands.add_parser(k)
        c.add_argument("--question", required=True)
        c.add_argument("--hybrid", action="store_true")
        if k == "ask":
            c.add_argument(
                "--backend",
                choices=("scripted", "replay", "deepseek"),
                default="scripted",
            )
            c.add_argument("--runtime", choices=("manual", "graph"), default="manual")
            c.add_argument("--offline", action="store_true")
            c.add_argument("--scope")
            c.add_argument("--replay-file", type=Path)
    for k in [
        "status",
        "history",
        "events",
        "accounting",
        "cancel",
        "resume",
        "report",
        "pending-draft",
        "export-report",
        "approve",
        "reject",
        "replay",
    ]:
        c = commands.add_parser(k)
        c.add_argument("--run-id", required=True)
        if k in ("approve", "reject"):
            c.add_argument("--approval-id", required=True)
        if k == "events":
            c.add_argument("--after", type=int, default=0)
        if k == "export-report":
            c.add_argument("--format", choices=["json", "md", "html"], default="json")
    c = commands.add_parser("eval")
    c.add_argument("--suite", choices=["quick"], required=True)
    c.add_argument("--offline", action="store_true", required=True)
    return p


def run(args):
    k = args.cmd
    root = args.local_db
    a = ApplicationService(root)
    if k == "show-config":
        return dict(
            default_backend="SCRIPTED",
            default_retrieval="BM25",
            network=False,
            scope="disabled",
        )
    if k == "build-index":
        return dict(snapshot=build().snapshot)
    if k in ("init-data", "query-experiments"):
        a.db.init()
        db = Library(root / "science.db")
        if k == "init-data":
            return dict(
                records=len(db.authority),
                dataset=db.version,
                lexical=lexical().snapshot,
            )
        page = db.page(
            args.dataset_version,
            {
                k: getattr(args, k)
                for k in (
                    "case",
                    "geometry",
                    "record",
                    "method",
                    "seed",
                    "degree",
                    "amplitude",
                    "n",
                )
            },
            args.limit,
            args.offset,
        )
        page["rows"] = page.pop("records")
        return page
    if k == "start":
        return a.start(args.question, hybrid=args.hybrid)
    if k == "ask":
        backend = None
        if args.backend == "deepseek":
            require(not args.offline and args.hybrid, "LIVE_DISABLED")
            from .live import authorized

            return authorized(args.scope, args.question, args.runtime)
        if args.backend == "replay":
            require(
                args.replay_file and args.replay_file.stat().st_size < 1000000,
                "REPLAY_MISMATCH",
            )
            backend = Gateway(
                "REPLAY", replay=json.loads(args.replay_file.read_text(encoding="utf8"))
            )
        e = Engine(root, args.hybrid, backend)
        runner = (GraphRuntime if args.runtime == "graph" else ManualRuntime)(e)
        s = asyncio.run(runner.run(args.question))
        return dict(
            mode=e.mode,
            runtime=args.runtime,
            attempts=s["attempts"],
            executed=s["executed"],
            delivered=s["delivered"],
            **s["result"],
        )
    if k == "list":
        return {"runs": a.list()}
    if k == "eval":
        e = Engine(root)
        out = []
        for q in [
            "比较 R001 R002 v1 的误差",
            "Poisson P015 P031 v1 收敛阶",
            "查询 R001",
            "xyzzyabc",
        ]:
            out.append(asyncio.run(ManualRuntime(e).run(q))["result"]["status"])
        require(
            out == ["ANSWERED", "ANSWERED", "CLARIFY", "ABSTAINED"], "CHECK_FAILURE"
        )
        return dict(mode="SCRIPTED", paid_posts=0, statuses=out)
    run = args.run_id
    if k == "export-report":
        return a.export(run, args.format)
    if k in ("approve", "reject"):
        return a.decide(run, args.approval_id, k)
    if k == "events":
        return dict(events=a.events(run, args.after))
    if k == "history":
        return dict(history=a.history(run))
    return getattr(a, k.replace("-", "_"))(run)


def main():
    try:
        data = run(parser().parse_args())
        print(dump(data))
        return {
            "FAILED": 2,
            "ABSTAINED": 3,
            "CLARIFY": 4,
            "PENDING_APPROVAL": 5,
            "EXPIRED": 6,
            "REJECTED": 7,
            "CANCELLED": 8,
        }.get(data.get("status"), 0)
    except Exception as ex:
        print(dump(dict(status="FAILED", code=error_code(ex))), file=sys.stderr)
        return 2
