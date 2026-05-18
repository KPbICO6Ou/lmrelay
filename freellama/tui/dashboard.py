#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rich.Live dashboard for freellama: providers / keys / events panels."""

import time

from rich.console import Console, Group
from rich.live import Live
from rich.panel import Panel
from rich.table import Table

# Local imports
from freellama import __version__
from freellama.config import load_config
from freellama.core.events import tail_events
from freellama.core.health import HealthTracker
from freellama.core.keys import KeyRing, mask_key
from freellama.core.paths import HEALTH_PATH


def health_bar(score: float, width: int = 12) -> str:
    filled = int(round(score * width))
    return "█" * filled + "░" * (width - filled)


def build_providers_panel(key_ring: KeyRing, health: HealthTracker) -> Panel:
    table = Table.grid(padding=(0, 1))
    table.add_column("provider")
    table.add_column("bar")
    table.add_column("score", justify="right")
    for provider in key_ring.providers_with_keys():
        keys = key_ring.get(provider)
        if not keys:
            continue
        avg = sum(health.score(provider, k) for k in keys) / max(1, len(keys))
        table.add_row(provider, health_bar(avg), f"{avg:.2f}")
    return Panel(table, title="Providers")


def build_keys_panel(key_ring: KeyRing, health: HealthTracker) -> Panel:
    table = Table.grid(padding=(0, 1))
    table.add_column("provider")
    table.add_column("key")
    table.add_column("score", justify="right")
    for provider in key_ring.providers_with_keys():
        for key in key_ring.get(provider):
            score = health.score(provider, key)
            table.add_row(provider, mask_key(key), f"{score:.2f}")
    return Panel(table, title="Keys")


def build_events_panel(limit: int = 14) -> Panel:
    events = tail_events(limit=limit)
    table = Table.grid(padding=(0, 1))
    table.add_column("time")
    table.add_column("event")
    for ev in events[-limit:]:
        ts = time.strftime("%H:%M:%S", time.localtime(ev.get("ts", time.time())))
        kind = ev.get("kind", "?")
        if kind == "dispatch":
            line = (f"{kind} {ev.get('outcome')} {ev.get('provider')}/"
                    f"{ev.get('model', '?')} key={ev.get('key', '?')}")
            err = ev.get("error_class")
            if err:
                line += f" err={err}"
        else:
            line = str(ev)
        table.add_row(ts, line)
    return Panel(table, title="Live events")


def build_header(config) -> Panel:
    auth = "on" if config.auth_token else "off"
    body = (
        f"[bold]freellama {__version__}[/bold]   "
        f"listening on {config.host}:{config.port}   "
        f"auth: {auth}   "
        f"home: {config.home}"
    )
    return Panel(body, title="freellama")


def run_dashboard(refresh_interval: float = 2.0) -> None:
    config = load_config()
    key_ring = KeyRing.from_env()
    health = HealthTracker.load(HEALTH_PATH, config.health_window)
    console = Console()

    def render():
        return Group(
            build_header(config),
            build_providers_panel(key_ring, health),
            build_keys_panel(key_ring, health),
            build_events_panel(),
        )

    try:
        with Live(render(), console=console, refresh_per_second=1 / max(0.1, refresh_interval)) as live:
            while True:
                time.sleep(refresh_interval)
                health = HealthTracker.load(HEALTH_PATH, config.health_window)
                live.update(render())
    except KeyboardInterrupt:
        console.print("\n[dim]Dashboard stopped.[/dim]")
