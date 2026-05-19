#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Failover router: ordered chain over (provider, key) pairs, health-sorted."""

import logging
from collections.abc import AsyncIterator

# Local imports
from freellama.core.cooldown import CooldownMatrix
from freellama.core.errors import CanonicalError, ErrorClass
from freellama.core.events import append_event
from freellama.core.health import HealthTracker
from freellama.core.keys import KeyRing, mask_key
from freellama.core.model_resolver import resolve_model_name
from freellama.core.types import (
    ChatRequest,
    ChatResponseChunk,
    EmbeddingRequest,
    EmbeddingResponse,
)
from freellama.providers.base import BaseProvider

logger = logging.getLogger(__name__)


def build_candidate_chain(
    model_name: str,
    providers: dict[str, BaseProvider],
    key_ring: KeyRing,
    capability_required: str,
) -> list[tuple[str, str, str]]:
    """Resolve model_name to a list of (provider, key, provider_model_id) triples.

    Triples are filtered by:
      - provider.supports(capability_required)
      - the key's models_allow glob list (if non-empty)
    """
    chain: list[tuple[str, str, str]] = []
    seen: set[tuple[str, str, str]] = set()
    for provider_name, provider_model_id in resolve_model_name(model_name, providers):
        provider = providers.get(provider_name)
        if provider is None or not provider.supports(capability_required):
            continue
        for entry in key_ring.get_entries(provider_name):
            if not entry.allows_model(provider_model_id):
                continue
            triple = (provider_name, entry.api_key, provider_model_id)
            if triple in seen:
                continue
            seen.add(triple)
            chain.append(triple)
    return chain


async def dispatch_chat(
    request: ChatRequest,
    providers: dict[str, BaseProvider],
    key_ring: KeyRing,
    cooldown: CooldownMatrix,
    health: HealthTracker,
    capability_required: str = "chat",
) -> AsyncIterator[ChatResponseChunk]:
    """Yield canonical chunks from the first provider that succeeds."""
    candidates = build_candidate_chain(
        model_name=request.model,
        providers=providers,
        key_ring=key_ring,
        capability_required=capability_required,
    )
    if not candidates:
        raise CanonicalError(
            ErrorClass.MODEL_NOT_FOUND, None,
            f"no provider+key found for model '{request.model}'",
        )

    candidates.sort(key=lambda c: -health.score(c[0], c[1]))

    last_error: CanonicalError | None = None
    for provider_name, api_key, provider_model_id in candidates:
        if cooldown.is_cooling(provider_name, api_key):
            continue
        provider = providers[provider_name]
        masked = mask_key(api_key) if api_key else "<no-key>"
        try:
            yielded_any = False
            async for chunk in provider.stream_chat(request, api_key, provider_model_id):
                if not yielded_any:
                    yielded_any = True
                    chunk.model = provider_model_id
                yield chunk
            health.record(provider_name, api_key, success=True)
            append_event({
                "kind":     "dispatch",
                "outcome":  "ok",
                "provider": provider_name,
                "model":    provider_model_id,
                "key":      masked,
            })
            return
        except CanonicalError as err:
            cooldown.mark(provider_name, api_key, err.error_class)
            health.record(provider_name, api_key, success=False)
            logger.warning(
                f"router: {provider_name}/{provider_model_id} key={masked}: {err}",
            )
            append_event({
                "kind":         "dispatch",
                "outcome":      "fail",
                "provider":     provider_name,
                "model":        provider_model_id,
                "key":          masked,
                "error_class":  err.error_class.value,
                "http_status":  err.http_status,
            })
            last_error = err
            continue
        except Exception as exc:
            unexpected = CanonicalError(
                ErrorClass.UNKNOWN, None, f"{type(exc).__name__}: {exc}",
            )
            cooldown.mark(provider_name, api_key, ErrorClass.UNKNOWN)
            health.record(provider_name, api_key, success=False)
            logger.warning(f"router: unexpected error in {provider_name}: {unexpected}")
            append_event({
                "kind":        "dispatch",
                "outcome":     "exception",
                "provider":    provider_name,
                "model":       provider_model_id,
                "key":         masked,
                "error_class": "unknown",
                "exception":   type(exc).__name__,
            })
            last_error = unexpected

    raise last_error or CanonicalError(
        ErrorClass.UNKNOWN, None, "all candidates exhausted",
    )


async def dispatch_embed(
    request: EmbeddingRequest,
    providers: dict[str, BaseProvider],
    key_ring: KeyRing,
    cooldown: CooldownMatrix,
    health: HealthTracker,
) -> EmbeddingResponse:
    """Synchronous embedding dispatch with the same failover loop."""
    candidates = build_candidate_chain(
        model_name=request.model,
        providers=providers,
        key_ring=key_ring,
        capability_required="embed",
    )
    if not candidates:
        raise CanonicalError(
            ErrorClass.MODEL_NOT_FOUND, None,
            f"no embed-capable provider+key for model '{request.model}'",
        )
    candidates.sort(key=lambda c: -health.score(c[0], c[1]))
    last_error: CanonicalError | None = None
    for provider_name, api_key, provider_model_id in candidates:
        if cooldown.is_cooling(provider_name, api_key):
            continue
        provider = providers[provider_name]
        try:
            result = await provider.embed(request, api_key, provider_model_id)
            health.record(provider_name, api_key, success=True)
            return result
        except CanonicalError as err:
            cooldown.mark(provider_name, api_key, err.error_class)
            health.record(provider_name, api_key, success=False)
            logger.warning(f"router/embed: {provider_name}: {err}")
            last_error = err
        except Exception as exc:
            unexpected = CanonicalError(
                ErrorClass.UNKNOWN, None, f"{type(exc).__name__}: {exc}",
            )
            cooldown.mark(provider_name, api_key, ErrorClass.UNKNOWN)
            health.record(provider_name, api_key, success=False)
            last_error = unexpected
    raise last_error or CanonicalError(ErrorClass.UNKNOWN, None, "all candidates exhausted")
