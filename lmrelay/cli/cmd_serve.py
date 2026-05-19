#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""lmrelay serve — run the FastAPI app via uvicorn."""

import argparse

import uvicorn

# Local imports
from lmrelay.config import load_config


def add_parser(sub: argparse._SubParsersAction) -> None:
    parser = sub.add_parser("serve", help="Run the lmrelay gateway")
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--reload", action="store_true", help="dev-mode auto-reload")
    parser.set_defaults(handler=handle)


def handle(args: argparse.Namespace) -> None:
    config = load_config()
    host = args.host or config.host
    port = args.port or config.port
    uvicorn.run(
        "lmrelay.server.app:app",
        host=host,
        port=port,
        reload=args.reload,
        log_config=None,
        access_log=False,
        proxy_headers=True,
        forwarded_allow_ips="*",
    )
