#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""freellama CLI entry point."""

import argparse
import sys

# Local imports
from freellama import __version__
from freellama.cli import (
    cmd_audit,
    cmd_bench,
    cmd_bind,
    cmd_dashboard,
    cmd_doctor,
    cmd_init,
    cmd_keys,
    cmd_list,
    cmd_migrate_ollama,
    cmd_ping,
    cmd_reload,
    cmd_run,
    cmd_serve,
    cmd_telemetry,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="freellama",
        description="Drop-in Ollama server backed by free cloud LLM tiers.",
    )
    parser.add_argument("--version", action="version", version=f"freellama {__version__}")
    sub = parser.add_subparsers(dest="command")

    cmd_init.add_parser(sub)
    cmd_serve.add_parser(sub)
    cmd_reload.add_parser(sub)
    cmd_keys.add_parser(sub)
    cmd_list.add_parser(sub)
    cmd_doctor.add_parser(sub)
    cmd_ping.add_parser(sub)
    cmd_audit.add_parser(sub)
    cmd_bench.add_parser(sub)
    cmd_run.add_parser(sub)
    cmd_bind.add_parser(sub)
    cmd_migrate_ollama.add_parser(sub)
    cmd_telemetry.add_parser(sub)
    cmd_dashboard.add_parser(sub)
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        sys.exit(1)
    handler = getattr(args, "handler", None)
    if handler is None:
        parser.print_help()
        sys.exit(1)
    handler(args)


if __name__ == "__main__":
    main()
