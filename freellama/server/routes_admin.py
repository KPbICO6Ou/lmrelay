#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Admin endpoints — auth-protected, used by `freellama reload`."""

import logging

from dotenv import load_dotenv
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

# Local imports
from freellama.config import load_config
from freellama.core.cooldown import CooldownMatrix
from freellama.core.keys import KeyRing
from freellama.core.paths import ENV_PATH

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/reload")
async def reload(request: Request) -> JSONResponse:
    """Re-read freellama.toml and .env, rebuild key_ring and provider filter.

    Host/port stays bound at startup; everything else is hot-swapped.
    Cooldowns are cleared (operator action — fresh state is expected).
    """
    if ENV_PATH.exists():
        load_dotenv(ENV_PATH, override=True)
    new_config = load_config()
    new_key_ring = KeyRing.from_env()
    app = request.app

    previous_providers = sorted(app.state.providers.keys())
    new_http = app.state.http
    from freellama.providers.registry import build_providers
    rebuilt = build_providers(new_http)
    if new_config.disabled_providers:
        for name in list(rebuilt.keys()):
            if name in new_config.disabled_providers:
                rebuilt.pop(name, None)

    app.state.config = new_config
    app.state.key_ring = new_key_ring
    app.state.providers = rebuilt
    app.state.cooldown = CooldownMatrix()
    current_providers = sorted(rebuilt.keys())

    logger.info(
        f"reload: providers {previous_providers} -> {current_providers}, "
        f"keys total={new_key_ring.total_key_count()}, "
        f"disabled={sorted(new_config.disabled_providers)}, "
        f"toml={new_config.toml_path}"
    )
    return JSONResponse({
        "status":             "ok",
        "toml_path":          str(new_config.toml_path) if new_config.toml_path else None,
        "providers":          current_providers,
        "previous_providers": previous_providers,
        "disabled_providers": sorted(new_config.disabled_providers),
        "total_keys":         new_key_ring.total_key_count(),
    })
