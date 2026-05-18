#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""freellama bind <agent> — write persistent config for the agent."""

import argparse

# Local imports
from freellama.config import load_config
from freellama.integrations.registry import INTEGRATIONS


def add_parser(sub: argparse._SubParsersAction) -> None:
    parser = sub.add_parser("bind", help="Write persistent config so an agent uses freellama")
    parser.add_argument("agent", choices=sorted(INTEGRATIONS.keys()))
    parser.set_defaults(handler=handle)


def handle(args: argparse.Namespace) -> None:
    config = load_config()
    host_for_url = "127.0.0.1" if config.host in ("0.0.0.0", "::") else config.host
    base_url = f"http://{host_for_url}:{config.port}"
    integration = INTEGRATIONS[args.agent]
    try:
        path = integration.bind(base_url)
    except NotImplementedError as exc:
        print(f"{args.agent}: bind not supported: {exc}")
        return
    print(f"Wrote {path}")
