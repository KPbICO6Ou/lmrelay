#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Move a local Ollama daemon off :11434 (default lmrelay port) and register
it as an lmrelay backend.

This is a one-shot host-level operation, not a runtime feature of lmrelay
itself — so it lives here in scripts/ rather than as a CLI subcommand.

Usage:
    python3 scripts/migrate-ollama.py              # print instructions only
    python3 scripts/migrate-ollama.py --apply      # patch systemd & restart
    python3 scripts/migrate-ollama.py --port 11435
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path


def home() -> Path:
    raw = os.getenv("LMRELAY_HOME")
    if raw:
        return Path(raw).expanduser().resolve()
    return Path.home() / ".lmrelay"


def main() -> None:
    parser = argparse.ArgumentParser(description="Migrate local Ollama to a non-default port.")
    parser.add_argument("--apply", action="store_true",
                        help="actually patch systemd unit / launchd plist")
    parser.add_argument("--port", type=int, default=11435)
    args = parser.parse_args()
    new_port = args.port

    binary = shutil.which("ollama")
    if not binary:
        print("ollama binary not found; nothing to migrate.")
        sys.exit(0)
    print(f"ollama binary: {binary}")

    if sys.platform == "darwin":
        print(f"On macOS, set:  launchctl setenv OLLAMA_HOST 127.0.0.1:{new_port}")
        print("Then restart Ollama from the menu bar.")
    elif sys.platform.startswith("linux"):
        print("On systemd, edit the ollama service to add:")
        print(f'  Environment="OLLAMA_HOST=127.0.0.1:{new_port}"')
        print("Then: systemctl daemon-reload && systemctl restart ollama")

    toml_path = home() / "lmrelay.toml"
    record_backend_url(toml_path, new_port)
    print(f'Recorded base_url = "http://127.0.0.1:{new_port}" under '
          f"[provider.ollama_backend] in {toml_path}.")
    print("lmrelay will pick up the local Ollama as a backend on next start.")

    if args.apply and sys.platform.startswith("linux"):
        try_systemd_apply(new_port)


def record_backend_url(toml_path: Path, port: int) -> None:
    """Set provider.ollama_backend.base_url in lmrelay.toml."""
    toml_path.parent.mkdir(parents=True, exist_ok=True)
    url_line = f'base_url = "http://127.0.0.1:{port}"'
    header = "[provider.ollama_backend]"

    if not toml_path.exists():
        toml_path.write_text(f"{header}\n{url_line}\n", encoding="utf-8")
        return

    text = toml_path.read_text(encoding="utf-8")

    if header not in text:
        sep = "" if text.endswith("\n") else "\n"
        toml_path.write_text(f"{text}{sep}\n{header}\n{url_line}\n", encoding="utf-8")
        return

    section_pattern = re.compile(
        r"(^\[provider\.ollama_backend\][^\[]*?)(?=^\[|\Z)",
        re.MULTILINE | re.DOTALL,
    )

    def patch(match: re.Match) -> str:
        block = match.group(1)
        if re.search(r"^\s*base_url\s*=", block, re.MULTILINE):
            return re.sub(r"^\s*base_url\s*=.*$", url_line, block,
                          count=1, flags=re.MULTILINE)
        trimmed = block.rstrip("\n")
        return f"{trimmed}\n{url_line}\n"

    new_text = section_pattern.sub(patch, text, count=1)
    toml_path.write_text(new_text, encoding="utf-8")


def try_systemd_apply(port: int) -> None:
    override_dir = Path("/etc/systemd/system/ollama.service.d")
    try:
        override_dir.mkdir(parents=True, exist_ok=True)
        override_path = override_dir / "host.conf"
        override_path.write_text(
            f'[Service]\nEnvironment="OLLAMA_HOST=127.0.0.1:{port}"\n',
            encoding="utf-8",
        )
        subprocess.run(["systemctl", "daemon-reload"], check=False)
        subprocess.run(["systemctl", "restart", "ollama"], check=False)
        print(f"Applied systemd override at {override_path}.")
    except (OSError, PermissionError) as exc:
        print(f"Could not write systemd override (run with sudo?): {exc}")


if __name__ == "__main__":
    main()
