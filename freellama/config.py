#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Single source of truth for runtime configuration."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# Local imports
from freellama.core.paths import ENV_PATH, FREELLAMA_HOME

if ENV_PATH.exists():
    load_dotenv(ENV_PATH, override=False)

TRUE_VALUES = ("1", "true", "yes", "on", "enabled")


@dataclass(frozen=True)
class FreellamaConfig:
    """Runtime config. Build via `load_config()`, never instantiate directly."""

    host: str
    port: int
    home: Path
    auth_token: str | None
    log_level: str
    telemetry_enabled: bool
    cooldown_seconds: int
    request_timeout: int
    health_window: int
    model_catalog_ttl: int
    ollama_backend_url: str | None
    cors_origins: list[str]
    metrics_enabled: bool


def parse_cors_origins(raw: str) -> list[str]:
    """Split comma-separated origins; '*' becomes a single-element list."""
    if not raw:
        return ["*"]
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


def load_config() -> FreellamaConfig:
    """Build config from environment. Called once on server startup and from CLI."""
    return FreellamaConfig(
        host=os.getenv("FREELLAMA_HOST", "0.0.0.0"),
        port=int(os.getenv("FREELLAMA_PORT", "11434")),
        home=FREELLAMA_HOME,
        auth_token=os.getenv("FREELLAMA_TOKEN") or None,
        log_level=os.getenv("FREELLAMA_LOG_LEVEL", "INFO").upper(),
        telemetry_enabled=os.getenv("FREELLAMA_TELEMETRY", "off").lower() in TRUE_VALUES,
        cooldown_seconds=int(os.getenv("FREELLAMA_COOLDOWN_SECONDS", "60")),
        request_timeout=int(os.getenv("FREELLAMA_REQUEST_TIMEOUT", "120")),
        health_window=int(os.getenv("FREELLAMA_HEALTH_WINDOW", "50")),
        model_catalog_ttl=int(os.getenv("FREELLAMA_MODEL_CATALOG_TTL", "21600")),
        ollama_backend_url=os.getenv("OLLAMA_BACKEND_URL") or None,
        cors_origins=parse_cors_origins(os.getenv("FREELLAMA_CORS_ORIGINS", "*")),
        metrics_enabled=os.getenv("FREELLAMA_METRICS", "off").lower() in TRUE_VALUES,
    )
