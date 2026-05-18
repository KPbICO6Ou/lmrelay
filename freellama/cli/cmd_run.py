#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""freellama run <agent> — env-inject + exec agent CLI."""

import argparse
import os

# Local imports
from freellama.config import load_config
from freellama.integrations.registry import INTEGRATIONS


def add_parser(sub: argparse._SubParsersAction) -> None:
    parser = sub.add_parser("run", help="Launch an agent CLI wired to freellama")
    parser.add_argument("agent", choices=sorted(INTEGRATIONS.keys()))
    parser.add_argument("agent_args", nargs=argparse.REMAINDER)
    parser.set_defaults(handler=handle)


def handle(args: argparse.Namespace) -> None:
    config = load_config()
    host_for_url = "127.0.0.1" if config.host in ("0.0.0.0", "::") else config.host
    base_url = f"http://{host_for_url}:{config.port}"
    integration = INTEGRATIONS[args.agent]
    spec = integration.prepare_launch(list(args.agent_args), base_url)
    env = {**os.environ, **spec.env_updates}
    if not spec.argv:
        print(f"Integration '{args.agent}' did not produce a launch command.")
        return
    os.execvpe(spec.argv[0], spec.argv, env)
