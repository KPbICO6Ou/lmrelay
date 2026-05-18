#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""freellama telemetry [on|off|status] — manage opt-in beacon."""

import argparse
import json

# Local imports
from freellama.core.telemetry import TelemetryState


def add_parser(sub: argparse._SubParsersAction) -> None:
    parser = sub.add_parser("telemetry", help="Manage opt-in telemetry beacon")
    parser.add_argument("action", choices=["on", "off", "status"])
    parser.set_defaults(handler=handle)


def handle(args: argparse.Namespace) -> None:
    state = TelemetryState.load()
    if args.action == "on":
        state.enabled = True
        state.save()
        print("Telemetry: ON. We send install_uuid, version, OS, counters — never prompts/keys/IPs.")
    elif args.action == "off":
        state.enabled = False
        state.save()
        print("Telemetry: OFF.")
    elif args.action == "status":
        print(json.dumps({
            "enabled":      state.enabled,
            "install_uuid": state.install_uuid,
            "last_sent_at": state.last_sent_at,
            "counters":     state.counters,
        }, indent=2))
