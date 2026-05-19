#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Filesystem paths used by freellama state."""

import os
from pathlib import Path


def resolve_home() -> Path:
    """Return the directory where freellama keeps its state."""
    raw = os.getenv("FREELLAMA_HOME")
    if raw:
        return Path(raw).expanduser().resolve()
    return Path.home() / ".freellama"


FREELLAMA_HOME = resolve_home()
ENV_PATH       = FREELLAMA_HOME / ".env"
HEALTH_PATH    = FREELLAMA_HOME / "health.json"
CATALOG_PATH   = FREELLAMA_HOME / "catalog.json"
EVENTS_PATH    = FREELLAMA_HOME / "events.jsonl"
WATCHER_PATH   = FREELLAMA_HOME / "watcher.json"
TELEMETRY_PATH = FREELLAMA_HOME / "telemetry.json"

TOML_CONFIG_NAME = "freellama.toml"
LOCAL_TOML_PATH  = Path.cwd() / TOML_CONFIG_NAME
HOME_TOML_PATH   = FREELLAMA_HOME / TOML_CONFIG_NAME


def find_toml_config() -> Path | None:
    """Return the first freellama.toml found in CWD, then in FREELLAMA_HOME."""
    cwd_candidate = Path.cwd() / TOML_CONFIG_NAME
    if cwd_candidate.exists():
        return cwd_candidate
    if HOME_TOML_PATH.exists():
        return HOME_TOML_PATH
    return None
