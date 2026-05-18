#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Append-only JSONL event log for the TUI dashboard and offline inspection."""

import json
import logging
import time
from pathlib import Path

# Local imports
from freellama.core.paths import EVENTS_PATH

logger = logging.getLogger(__name__)

MAX_EVENTS_FILE_BYTES = 10 * 1024 * 1024


def append_event(event: dict, path: Path = EVENTS_PATH) -> None:
    """Append one JSON-encoded event line. Best-effort: never raises."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        record = {"ts": time.time(), **event}
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, separators=(",", ":")) + "\n")
        try:
            if path.stat().st_size > MAX_EVENTS_FILE_BYTES:
                rotate_path = path.with_suffix(".jsonl.1")
                path.replace(rotate_path)
        except OSError:
            pass
    except OSError as exc:
        logger.debug(f"events: append failed: {type(exc).__name__}: {exc}")


def tail_events(path: Path = EVENTS_PATH, limit: int = 200) -> list[dict]:
    """Return the last `limit` events; missing file → empty list."""
    if not path.exists():
        return []
    try:
        with path.open(encoding="utf-8") as fh:
            lines = fh.readlines()[-limit:]
        results: list[dict] = []
        for line in lines:
            line = line.strip()
            if not line:
                continue
            try:
                results.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return results
    except OSError:
        return []
