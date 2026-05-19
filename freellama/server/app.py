#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FastAPI application factory + lifespan singletons."""

import asyncio
import logging
from contextlib import asynccontextmanager, suppress

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Local imports
from freellama import __version__
from freellama.config import load_config
from freellama.core.cooldown import CooldownMatrix
from freellama.core.health import HealthTracker
from freellama.core.keys import KeyRing
from freellama.core.model_catalog import ModelCatalog
from freellama.core.paths import CATALOG_PATH, HEALTH_PATH
from freellama.logging_setup import setup_logging
from freellama.providers.registry import build_providers, refresh_all_catalogs
from freellama.server import errors as error_handlers
from freellama.server import (
    middleware,
    routes_admin,
    routes_anthropic,
    routes_health,
    routes_ollama,
    routes_openai,
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    config = load_config()
    setup_logging(config.log_level)

    http_client = httpx.AsyncClient(timeout=config.request_timeout)
    providers = build_providers(http_client)
    if config.disabled_providers:
        skipped = sorted(name for name in providers if name in config.disabled_providers)
        for name in skipped:
            providers.pop(name, None)
        if skipped:
            logger.info(f"disabled providers (FREELLAMA_DISABLED_PROVIDERS): {', '.join(skipped)}")
    key_ring = KeyRing.from_env()

    app.state.config    = config
    app.state.http      = http_client
    app.state.providers = providers
    app.state.key_ring  = key_ring
    app.state.cooldown  = CooldownMatrix()
    app.state.health    = HealthTracker.load(HEALTH_PATH, config.health_window)
    app.state.catalog   = ModelCatalog.load(CATALOG_PATH, config.model_catalog_ttl)

    if app.state.catalog.is_fresh():
        for provider_name, provider in providers.items():
            cached = app.state.catalog.get_provider_models(provider_name)
            if cached:
                provider.catalog = cached

    logger.info(f"freellama {__version__} starting on {config.host}:{config.port}")
    logger.info(f"providers with keys: {key_ring.providers_with_keys()}")
    if config.host == "0.0.0.0" and not config.auth_token:
        print_security_banner(config.port)

    if not app.state.catalog.is_fresh():
        app.state.catalog_refresh_task = asyncio.create_task(refresh_catalogs_task(app))

    try:
        yield
    finally:
        try:
            app.state.health.flush()
        except Exception as exc:
            logger.warning(f"health flush failed: {type(exc).__name__}: {exc}")
        with suppress(Exception):
            await http_client.aclose()
        logger.info("freellama shutdown complete")


async def refresh_catalogs_task(app: FastAPI) -> None:
    try:
        counts = await refresh_all_catalogs(app.state.providers, app.state.key_ring)
        for name, provider in app.state.providers.items():
            app.state.catalog.set_provider_models(name, provider.list_models())
        app.state.catalog.flush()
        logger.info(f"catalog refreshed: {counts}")
    except Exception as exc:
        logger.warning(f"catalog refresh task failed: {type(exc).__name__}: {exc}")


def print_security_banner(port: int) -> None:
    banner = (
        "\n"
        "============================================================\n"
        f"  freellama is listening on 0.0.0.0:{port} without auth.\n"
        "  Anyone on your LAN can use your provider keys and exhaust\n"
        "  your free quotas.\n"
        "\n"
        "  Recommended:\n"
        "    export FREELLAMA_TOKEN=$(openssl rand -hex 16)\n"
        "  Or bind to localhost only:\n"
        "    freellama serve --host 127.0.0.1\n"
        "============================================================"
    )
    logger.warning(banner)


def build_app() -> FastAPI:
    app = FastAPI(
        title="freellama",
        version=__version__,
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url=None,
    )
    config_for_cors = load_config()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config_for_cors.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    middleware.register(app)
    error_handlers.register(app)

    app.include_router(routes_health.router)
    app.include_router(routes_admin.router, prefix="/admin")
    app.include_router(routes_ollama.router, prefix="/api")
    app.include_router(routes_openai.router, prefix="/v1")
    app.include_router(routes_anthropic.router, prefix="/anthropic/v1")
    return app


app = build_app()
