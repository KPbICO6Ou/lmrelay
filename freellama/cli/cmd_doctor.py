#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""freellama doctor — pre-flight checks: ports, /etc/hosts, agent-specific."""

import argparse
import shutil
import socket
import sys
from pathlib import Path

from rich.console import Console

# Local imports
from freellama.config import load_config
from freellama.core.keys import KeyRing

SUSPICIOUS_HOSTS = (
    "api.openai.com",
    "api.anthropic.com",
    "openrouter.ai",
    "api.groq.com",
    "api.cerebras.ai",
)


def add_parser(sub: argparse._SubParsersAction) -> None:
    parser = sub.add_parser("doctor", help="Pre-flight checks")
    parser.add_argument("--claude", action="store_true")
    parser.add_argument("--openclaw", action="store_true")
    parser.set_defaults(handler=handle)


def handle(args: argparse.Namespace) -> None:
    console = Console()
    ok = True

    config = load_config()
    console.print(f"freellama home: [cyan]{config.home}[/cyan]")
    console.print(f"bind: [cyan]{config.host}:{config.port}[/cyan]   "
                  f"auth: [cyan]{'on' if config.auth_token else 'off'}[/cyan]")

    key_ring = KeyRing.from_env()
    providers = key_ring.providers_with_keys()
    if providers:
        console.print(f"[green]OK[/green] providers with keys: {', '.join(providers)}")
    else:
        console.print("[red]FAIL[/red] no provider keys configured. Run `freellama init`.")
        ok = False

    if check_port_free(config.host, config.port):
        console.print(f"[green]OK[/green] port {config.port} is free")
    else:
        console.print(f"[yellow]WARN[/yellow] port {config.port} is in use "
                      "(another Ollama running? See `freellama migrate-ollama`.)")

    suspicious = scan_hosts_file()
    if suspicious:
        console.print(f"[yellow]WARN[/yellow] /etc/hosts overrides found: {', '.join(suspicious)}")
        ok = False
    else:
        console.print("[green]OK[/green] /etc/hosts: no provider hostnames overridden")

    if args.claude:
        claude_bin = shutil.which("claude")
        if claude_bin:
            console.print(f"[green]OK[/green] claude found: {claude_bin}")
        else:
            console.print("[red]FAIL[/red] claude binary not found in PATH")
            ok = False

    if args.openclaw:
        oc_bin = shutil.which("openclaw")
        if oc_bin:
            console.print(f"[green]OK[/green] openclaw found: {oc_bin}")
        else:
            console.print("[red]FAIL[/red] openclaw binary not found in PATH")
            ok = False

    sys.exit(0 if ok else 1)


def check_port_free(host: str, port: int) -> bool:
    bind_host = "127.0.0.1" if host == "0.0.0.0" else host
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(0.5)
        result = sock.connect_ex((bind_host, port))
        sock.close()
        return result != 0
    except OSError:
        return True


def scan_hosts_file() -> list[str]:
    path = Path("/etc/hosts")
    if not path.exists():
        return []
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []
    found: list[str] = []
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        for host in SUSPICIOUS_HOSTS:
            if host in line:
                found.append(host)
    return sorted(set(found))
