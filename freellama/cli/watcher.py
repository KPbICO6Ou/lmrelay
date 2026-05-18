#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""freellama-watcher: background probe of head-of-chain. Auto-rotates on failure."""

import argparse
import json
import logging
import signal
import time
from datetime import datetime
from pathlib import Path

import httpx

# Local imports
from freellama.config import load_config
from freellama.core.paths import WATCHER_PATH
from freellama.logging_setup import setup_logging

logger = logging.getLogger(__name__)


def probe_chat(base_url: str, auth_token: str | None) -> tuple[bool, str]:
    headers = {"Content-Type": "application/json"}
    if auth_token:
        headers["Authorization"] = f"Bearer {auth_token}"
    payload = {
        "model":      "free",
        "messages":   [{"role": "user", "content": "ping"}],
        "max_tokens": 1,
        "stream":     False,
    }
    try:
        response = httpx.post(
            f"{base_url}/v1/chat/completions",
            json=payload, headers=headers, timeout=20,
        )
    except httpx.RequestError as exc:
        return False, f"transport: {type(exc).__name__}"
    if response.status_code == 200:
        return True, "ok"
    return False, f"http_{response.status_code}"


def load_state(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    tmp.replace(path)


def run_daemon(interval: int) -> None:
    config = load_config()
    setup_logging(config.log_level)
    bind_host = "127.0.0.1" if config.host in ("0.0.0.0", "::") else config.host
    base_url = f"http://{bind_host}:{config.port}"
    state = load_state(WATCHER_PATH)
    running = True

    def stop(signum, frame):
        nonlocal running
        logger.info("Watcher stopping (signal received)")
        running = False

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)

    logger.info(f"freellama-watcher started, interval={interval}s, base={base_url}")
    while running:
        ok, detail = probe_chat(base_url, config.auth_token)
        state["last_probe_at"] = datetime.now().isoformat()
        state["last_probe_ok"] = ok
        state["last_probe_detail"] = detail
        if ok:
            state["last_ok_at"] = state["last_probe_at"]
            logger.info(f"head OK ({detail})")
        else:
            state["rotation_count"] = state.get("rotation_count", 0) + 1
            state["last_failure_at"] = state["last_probe_at"]
            state["last_failure_reason"] = detail
            logger.warning(f"head FAILED ({detail}); router will self-heal on next call")
        save_state(WATCHER_PATH, state)
        if interval <= 0:
            break
        for _ in range(interval):
            if not running:
                break
            time.sleep(1)


def main() -> None:
    parser = argparse.ArgumentParser(prog="freellama-watcher")
    parser.add_argument("--interval", "-i", type=int, default=60)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--status", "-s", action="store_true")
    args = parser.parse_args()

    if args.status:
        print(json.dumps(load_state(WATCHER_PATH), indent=2))
        return
    if args.once:
        run_daemon(0)
        return
    run_daemon(args.interval)


if __name__ == "__main__":
    main()
