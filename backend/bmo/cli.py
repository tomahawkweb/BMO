"""Command line entry for BMO."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from bmo.db import init_db
from bmo.home import BmoHome, ensure_layout


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="bmo", description="BMO local companion")
    sub = parser.add_subparsers(dest="command", required=True)

    serve = sub.add_parser("serve", help="Start the local BMO service")
    serve.add_argument("--host", default=os.environ.get("BMO_HOST", "0.0.0.0"))
    serve.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("PORT") or os.environ.get("BMO_PORT") or 8788),
    )

    init = sub.add_parser("init", help="Create a local home at a path")
    init.add_argument("path", type=Path)

    args = parser.parse_args(argv)
    if args.command == "init":
        home = BmoHome(root=args.path.expanduser().resolve(), source="init")
        ensure_layout(home)
        engine = init_db(home.database_path)
        engine.dispose()
        print("Prepared {}".format(home.root))
        return
    if args.command == "serve":
        import uvicorn

        uvicorn.run(
            "bmo.main:create_app",
            factory=True,
            host=args.host,
            port=args.port,
            log_level="info",
        )
        return
    sys.exit(2)
