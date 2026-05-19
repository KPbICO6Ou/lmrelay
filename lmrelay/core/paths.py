#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Filesystem paths used by lmrelay state."""

import os
from pathlib import Path


def resolve_home() -> Path:
    """Return the directory where lmrelay keeps its state."""
    raw = os.getenv("LMRELAY_HOME")
    if raw:
        return Path(raw).expanduser().resolve()
    return Path.home() / ".lmrelay"


LMRELAY_HOME = resolve_home()
ENV_PATH       = LMRELAY_HOME / ".env"
HEALTH_PATH    = LMRELAY_HOME / "health.json"
CATALOG_PATH   = LMRELAY_HOME / "catalog.json"
EVENTS_PATH    = LMRELAY_HOME / "events.jsonl"
WATCHER_PATH   = LMRELAY_HOME / "watcher.json"
TELEMETRY_PATH = LMRELAY_HOME / "telemetry.json"

TOML_CONFIG_NAME = "lmrelay.toml"
LOCAL_TOML_PATH  = Path.cwd() / TOML_CONFIG_NAME
HOME_TOML_PATH   = LMRELAY_HOME / TOML_CONFIG_NAME


def find_toml_config() -> Path | None:
    """Return the first lmrelay.toml found in CWD, then in LMRELAY_HOME."""
    cwd_candidate = Path.cwd() / TOML_CONFIG_NAME
    if cwd_candidate.exists():
        return cwd_candidate
    if HOME_TOML_PATH.exists():
        return HOME_TOML_PATH
    return None
