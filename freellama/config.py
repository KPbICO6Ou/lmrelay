#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Single source of truth for runtime configuration.

Resolution order, lowest to highest priority:
  1. built-in defaults
  2. freellama.toml (./freellama.toml or ~/.freellama/freellama.toml)
  3. ~/.freellama/.env
  4. process environment variables
"""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

# Local imports
from freellama.core.paths import ENV_PATH, FREELLAMA_HOME
from freellama.core.toml_config import load_toml_data, loaded_config_path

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
    disabled_providers: frozenset[str]
    toml_path: Path | None


def parse_cors_origins(raw: str) -> list[str]:
    """Split comma-separated origins; '*' becomes a single-element list."""
    if not raw:
        return ["*"]
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


def parse_disabled_providers(raw: str) -> frozenset[str]:
    """Comma-separated provider names that should be skipped by the router."""
    if not raw:
        return frozenset()
    return frozenset(name.strip().lower() for name in raw.split(",") if name.strip())


def _bool(value: Any, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in TRUE_VALUES
    return default


def _env_or(value: Any, env_name: str, transform=lambda x: x):
    """Process env var wins over the TOML value."""
    env_value = os.getenv(env_name)
    if env_value is not None and env_value != "":
        return transform(env_value)
    return value


def load_config() -> FreellamaConfig:
    """Build config from TOML + .env + process env. Called at startup and on reload."""
    toml = load_toml_data()
    server   = toml.get("server")    or {}
    runtime  = toml.get("runtime")   or {}
    telem    = toml.get("telemetry") or {}
    cors_blk = toml.get("cors")      or {}
    metrics  = toml.get("metrics")   or {}

    cors_origins = cors_blk.get("origins")
    if not isinstance(cors_origins, list):
        cors_origins = None

    disabled_from_toml = runtime.get("disabled_providers") or []
    disabled_set = frozenset(str(name).lower() for name in disabled_from_toml)
    disabled_env = parse_disabled_providers(os.getenv("FREELLAMA_DISABLED_PROVIDERS", ""))
    disabled = disabled_set | disabled_env

    return FreellamaConfig(
        host=_env_or(server.get("host", "0.0.0.0"), "FREELLAMA_HOST"),
        port=int(_env_or(server.get("port", 11434), "FREELLAMA_PORT")),
        home=FREELLAMA_HOME,
        auth_token=(os.getenv("FREELLAMA_TOKEN") or server.get("auth_token") or None) or None,
        log_level=str(_env_or(server.get("log_level", "INFO"), "FREELLAMA_LOG_LEVEL")).upper(),
        telemetry_enabled=_bool(
            os.getenv("FREELLAMA_TELEMETRY", str(telem.get("enabled", False))),
            default=bool(telem.get("enabled", False)),
        ),
        cooldown_seconds=int(_env_or(
            runtime.get("cooldown_seconds", 60), "FREELLAMA_COOLDOWN_SECONDS")),
        request_timeout=int(_env_or(
            runtime.get("request_timeout", 120), "FREELLAMA_REQUEST_TIMEOUT")),
        health_window=int(_env_or(
            runtime.get("health_window", 50), "FREELLAMA_HEALTH_WINDOW")),
        model_catalog_ttl=int(_env_or(
            runtime.get("model_catalog_ttl", 21600), "FREELLAMA_MODEL_CATALOG_TTL")),
        ollama_backend_url=(
            os.getenv("OLLAMA_BACKEND_URL")
            or (toml.get("provider") or {}).get("ollama_backend", {}).get("base_url")
            or None
        ),
        cors_origins=parse_cors_origins(os.getenv("FREELLAMA_CORS_ORIGINS", "")) if os.getenv("FREELLAMA_CORS_ORIGINS") else (cors_origins or ["*"]),
        metrics_enabled=_bool(
            os.getenv("FREELLAMA_METRICS", str(metrics.get("enabled", False))),
            default=bool(metrics.get("enabled", False)),
        ),
        disabled_providers=disabled,
        toml_path=loaded_config_path(),
    )
