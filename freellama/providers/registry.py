#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Provider registry — single place to instantiate and look up providers."""

import logging

import httpx

# Local imports
from freellama.core.keys import PROVIDER_NAMES, KeyRing
from freellama.providers.base import BaseProvider
from freellama.providers.cerebras import CerebrasProvider
from freellama.providers.cloudflare_wai import CloudflareWaiProvider
from freellama.providers.groq import GroqProvider
from freellama.providers.huggingface import HuggingFaceProvider
from freellama.providers.nvidia_nim import NvidiaNimProvider
from freellama.providers.ollama_backend import OllamaBackendProvider
from freellama.providers.openrouter import OpenRouterProvider

logger = logging.getLogger(__name__)

__all__ = ["PROVIDER_NAMES", "build_providers", "refresh_all_catalogs"]


def build_providers(http: httpx.AsyncClient) -> dict[str, BaseProvider]:
    return {
        "openrouter":     OpenRouterProvider(http),
        "groq":           GroqProvider(http),
        "nvidia_nim":     NvidiaNimProvider(http),
        "huggingface":    HuggingFaceProvider(http),
        "cerebras":       CerebrasProvider(http),
        "cloudflare_wai": CloudflareWaiProvider(http),
        "ollama_backend": OllamaBackendProvider(http),
    }


async def refresh_all_catalogs(
    providers: dict[str, BaseProvider],
    key_ring: KeyRing,
) -> dict[str, int]:
    """Refresh each provider's free-model catalog. Returns {provider: count}. Best-effort."""
    counts: dict[str, int] = {}
    for name, provider in providers.items():
        keys = key_ring.get(name)
        if not keys:
            counts[name] = 0
            continue
        try:
            await provider.refresh_catalog(keys[0])
            counts[name] = len(provider.list_models())
        except Exception as exc:
            counts[name] = 0
            logger.warning(f"catalog refresh failed for {name}: {type(exc).__name__}: {exc}")
    return counts
