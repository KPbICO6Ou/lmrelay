#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""freellama.toml loader.

The TOML file is sectioned by provider, with one [[provider.X.keys]] table
per credential. Process env vars layer on top of these values; if a key
is present in both, env wins (so Docker / systemd can override without
editing the file).
"""

import logging
import tomllib
from pathlib import Path

# Local imports
from freellama.core.paths import find_toml_config

logger = logging.getLogger(__name__)


def load_toml_data(path: Path | None = None) -> dict:
    """Return the parsed TOML dict, or {} if no config is present."""
    target = path if path is not None else find_toml_config()
    if target is None:
        return {}
    try:
        with target.open("rb") as fh:
            return tomllib.load(fh)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        logger.warning(f"toml: failed to read {target}: {type(exc).__name__}: {exc}")
        return {}


def loaded_config_path() -> Path | None:
    return find_toml_config()


def extract_provider_keys(data: dict, provider: str) -> list[str]:
    """Return [api_key, ...] for the given provider section. Empty if missing."""
    section = (data.get("provider") or {}).get(provider) or {}
    keys = section.get("keys") or []
    result: list[str] = []
    for entry in keys:
        if isinstance(entry, dict):
            api_key = entry.get("api_key")
            if isinstance(api_key, str) and api_key:
                result.append(api_key)
    return result


def extract_provider_key_entries(data: dict, provider: str) -> list[dict]:
    """Return the raw [[provider.X.keys]] dicts (with label/models/etc).

    Drops entries without an `api_key`. Preserves TOML ordering.
    """
    section = (data.get("provider") or {}).get(provider) or {}
    keys = section.get("keys") or []
    return [entry for entry in keys if isinstance(entry, dict) and entry.get("api_key")]


def extract_provider_field(data: dict, provider: str, field: str) -> str | None:
    section = (data.get("provider") or {}).get(provider) or {}
    value = section.get(field)
    if isinstance(value, str) and value:
        return value
    return None
