#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""freellama dashboard — TUI built on rich.Live."""

import argparse

# Local imports
from freellama.tui.dashboard import run_dashboard


def add_parser(sub: argparse._SubParsersAction) -> None:
    parser = sub.add_parser("dashboard", help="Run the TUI dashboard")
    parser.add_argument("--refresh-interval", type=float, default=2.0)
    parser.set_defaults(handler=handle)


def handle(args: argparse.Namespace) -> None:
    run_dashboard(refresh_interval=args.refresh_interval)
