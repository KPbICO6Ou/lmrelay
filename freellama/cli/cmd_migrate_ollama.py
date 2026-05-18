#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""freellama migrate-ollama — move a local Ollama daemon from :11434 to :11435."""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

# Local imports
from freellama.core.paths import ENV_PATH, FREELLAMA_HOME


def add_parser(sub: argparse._SubParsersAction) -> None:
    parser = sub.add_parser("migrate-ollama", help="Move local Ollama to :11435 and register it as backend")
    parser.add_argument("--apply", action="store_true",
                        help="actually patch systemd unit / launchd plist")
    parser.add_argument("--port", type=int, default=11435)
    parser.set_defaults(handler=handle)


def handle(args: argparse.Namespace) -> None:
    new_port = args.port

    binary = shutil.which("ollama")
    if not binary:
        print("ollama binary not found; nothing to migrate.")
        sys.exit(0)
    print(f"ollama binary: {binary}")

    instructions = []
    if sys.platform == "darwin":
        instructions.append(
            "On macOS, set:  launchctl setenv OLLAMA_HOST 127.0.0.1:{port}\n"
            "Then restart Ollama from the menu bar."
        )
    elif sys.platform.startswith("linux"):
        instructions.append(
            "On systemd, edit the ollama service to add:\n"
            "  Environment=\"OLLAMA_HOST=127.0.0.1:{port}\"\n"
            "Then: systemctl daemon-reload && systemctl restart ollama"
        )
    for line in instructions:
        print(line.format(port=new_port))

    record_in_env(new_port)
    print(f"Recorded OLLAMA_BACKEND_URL=http://127.0.0.1:{new_port} in {ENV_PATH}.")
    print("freellama will pick up the local Ollama as a backend on next start.")

    if args.apply and sys.platform.startswith("linux"):
        try_systemd_apply(new_port)


def record_in_env(port: int) -> None:
    FREELLAMA_HOME.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    if ENV_PATH.exists():
        lines = ENV_PATH.read_text(encoding="utf-8").splitlines()
        lines = [line for line in lines if not line.startswith("OLLAMA_BACKEND_URL=")]
    lines.append(f"OLLAMA_BACKEND_URL=http://127.0.0.1:{port}")
    ENV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def try_systemd_apply(port: int) -> None:
    override_dir = Path("/etc/systemd/system/ollama.service.d")
    try:
        override_dir.mkdir(parents=True, exist_ok=True)
        override_path = override_dir / "host.conf"
        override_path.write_text(
            f"[Service]\nEnvironment=\"OLLAMA_HOST=127.0.0.1:{port}\"\n",
            encoding="utf-8",
        )
        subprocess.run(["systemctl", "daemon-reload"], check=False)
        subprocess.run(["systemctl", "restart", "ollama"], check=False)
        print(f"Applied systemd override at {override_path}.")
    except (OSError, PermissionError) as exc:
        print(f"Could not write systemd override (run with sudo?): {exc}")
