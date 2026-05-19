#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""freellama keys — show recognised provider keys, health, cooldown state."""

import argparse
import json

from rich.console import Console
from rich.table import Table

# Local imports
from freellama.config import load_config
from freellama.core.health import HealthTracker
from freellama.core.keys import KeyRing, mask_key
from freellama.core.paths import HEALTH_PATH


def add_parser(sub: argparse._SubParsersAction) -> None:
    parser = sub.add_parser("keys", help="Show recognised provider keys and health")
    parser.add_argument("--json", action="store_true", help="emit as JSON")
    parser.set_defaults(handler=handle)


def handle(args: argparse.Namespace) -> None:
    config = load_config()
    key_ring = KeyRing.from_env()
    health = HealthTracker.load(HEALTH_PATH, config.health_window)

    rows: list[dict] = []
    for provider in key_ring.providers_with_keys():
        for entry in key_ring.get_entries(provider):
            rows.append({
                "provider": provider,
                "key":      mask_key(entry.api_key),
                "label":    entry.label,
                "models":   list(entry.models_allow),
                "score":    round(health.score(provider, entry.api_key), 3),
                "samples":  health.sample_count(provider, entry.api_key),
            })

    if args.json:
        print(json.dumps({"keys": rows, "providers": key_ring.providers_with_keys()}, indent=2))
        return

    console = Console()
    table = Table(title="freellama keys")
    table.add_column("provider")
    table.add_column("key")
    table.add_column("label")
    table.add_column("models")
    table.add_column("health", justify="right")
    table.add_column("samples", justify="right")
    for row in rows:
        models_cell = ", ".join(row["models"]) if row["models"] else "[dim]any[/dim]"
        table.add_row(
            row["provider"],
            row["key"],
            row["label"] or "[dim]-[/dim]",
            models_cell,
            f"{row['score']:.2f}",
            str(row["samples"]),
        )
    if not rows:
        console.print("[yellow]No provider keys configured. Run `freellama init`.[/yellow]")
    else:
        console.print(table)
