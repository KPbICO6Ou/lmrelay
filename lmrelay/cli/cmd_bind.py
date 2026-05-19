#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""lmrelay bind <agent> — write persistent config for the agent."""

import argparse

# Local imports
from lmrelay.config import load_config
from lmrelay.integrations.registry import INTEGRATIONS


def add_parser(sub: argparse._SubParsersAction) -> None:
    parser = sub.add_parser("bind", help="Write persistent config so an agent uses lmrelay")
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
