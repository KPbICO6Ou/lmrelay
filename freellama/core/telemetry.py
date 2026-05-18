#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Opt-in telemetry beacon. Default OFF. Never sends prompts/keys/hostnames."""

import json
import logging
import platform
import sys
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

# Local imports
from freellama import __version__
from freellama.core.paths import TELEMETRY_PATH

logger = logging.getLogger(__name__)

BEACON_URL = "https://t.freellama.dev/v1/beacon"
BEACON_TIMEOUT = 5.0


@dataclass
class TelemetryState:
    install_uuid: str
    enabled: bool
    last_sent_at: float = 0.0
    counters: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path = TELEMETRY_PATH) -> "TelemetryState":
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                return cls(
                    install_uuid=data.get("install_uuid") or str(uuid.uuid4()),
                    enabled=bool(data.get("enabled", False)),
                    last_sent_at=float(data.get("last_sent_at", 0.0)),
                    counters=dict(data.get("counters", {})),
                )
            except (json.JSONDecodeError, OSError, ValueError):
                pass
        return cls(install_uuid=str(uuid.uuid4()), enabled=False)

    def save(self, path: Path = TELEMETRY_PATH) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps({
                "install_uuid": self.install_uuid,
                "enabled":      self.enabled,
                "last_sent_at": self.last_sent_at,
                "counters":     self.counters,
            }, indent=2),
            encoding="utf-8",
        )
        tmp.replace(path)


def build_payload(state: TelemetryState, uptime_hours: float) -> dict:
    return {
        "install_uuid":   state.install_uuid,
        "freellama":      __version__,
        "python":         sys.version.split()[0],
        "os":             platform.system().lower(),
        "uptime_hours":   round(uptime_hours, 2),
        "requests_total": int(state.counters.get("requests_total", 0)),
        "tokens_total":   int(state.counters.get("tokens_total", 0)),
        "providers_used": list(state.counters["providers_used"])
        if isinstance(state.counters.get("providers_used"), list) else [],
    }


def send_beacon(state: TelemetryState, uptime_hours: float) -> bool:
    """Best-effort POST. Never raises."""
    if not state.enabled:
        return False
    payload = build_payload(state, uptime_hours)
    try:
        httpx.post(BEACON_URL, json=payload, timeout=BEACON_TIMEOUT)
        state.last_sent_at = time.time()
        return True
    except (httpx.RequestError, Exception) as exc:
        logger.debug(f"telemetry: beacon failed: {type(exc).__name__}: {exc}")
        return False
