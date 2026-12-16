import argparse
import logging
from pathlib import Path
import uvicorn
from .repository import Board
from .app import create


def main():
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["issue", "revoke", "serve", "diagnose"])
    p.add_argument("--root", type=Path, default=Path("var/local"))
    p.add_argument("--user", choices=["A", "B"])
    p.add_argument("--port", type=int, default=8731)
    p.add_argument("--vectors", action="store_true")
    p.add_argument("--live-approval", type=Path)
    a = p.parse_args()
    if a.action in ("issue", "revoke"):
        if not a.user:
            p.error("--user required")
        board = Board(a.root)
        if a.action == "issue":
            print(board.issue(a.user))
        else:
            board.revoke(a.user)
    elif a.action == "diagnose":
        import sqlite3

        with sqlite3.connect(
            (a.root / "service.db").resolve().as_uri() + "?mode=ro", uri=True
        ) as db:
            print(
                db.execute("SELECT state,count(*) FROM jobs GROUP BY state").fetchall()
            )
    else:
        logging.basicConfig(level=logging.INFO)
        server = create(
            a.root,
            vectors=a.vectors,
            mode="LIVE" if a.live_approval else "SCRIPTED_LOCAL",
            approval=a.live_approval,
        )
        uvicorn.run(
            server,
            host="127.0.0.1",
            port=a.port,
            access_log=False,
            proxy_headers=False,
            timeout_graceful_shutdown=5,
            limit_concurrency=80,
        )


if __name__ == "__main__":
    main()
