#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""OpenRouter provider — full surface (chat, stream, tools, embed, vision)."""

import logging
from collections.abc import AsyncIterator

import httpx

# Local imports
from freellama.core.types import (
    ChatRequest,
    ChatResponseChunk,
    EmbeddingRequest,
    EmbeddingResponse,
)
from freellama.providers.base import BaseProvider
from freellama.providers.openai_compat import (
    chat_openai_compatible_nonstream,
    classify_http_error,
    classify_transport_error,
    embed_openai_compatible,
    stream_chat_openai_compatible,
)

logger = logging.getLogger(__name__)

OPENROUTER_BASE = "https://openrouter.ai/api/v1"
APP_HEADERS = {
    "HTTP-Referer": "https://github.com/freellama/freellama",
    "X-Title":      "freellama",
}


def classify_tier(model: dict) -> str:
    """Return 'free' or 'paid' for an OpenRouter model based on pricing.

    The OR /models response carries pricing.prompt as a string-encoded
    price-per-token. `0` means free; anything else means paid. We treat
    a missing / unparseable price as paid, defensively. Models whose id
    ends in `:free` are accepted as free even when pricing is absent —
    OR sometimes ships free variants without a pricing block.
    """
    pricing = (model.get("pricing") or {})
    prompt_price = pricing.get("prompt")
    if prompt_price is not None:
        try:
            if float(prompt_price) == 0:
                return "free"
            return "paid"
        except (TypeError, ValueError):
            pass
    return "free" if ":free" in (model.get("id") or "") else "paid"


def is_free_model(model: dict) -> bool:
    """Kept for backwards compatibility / direct callers — tier classifier."""
    return classify_tier(model) == "free"


class OpenRouterProvider(BaseProvider):
    name = "openrouter"

    def __init__(self, http: httpx.AsyncClient):
        super().__init__()
        self.http = http

    def supports(self, capability: str) -> bool:
        return capability in {"chat", "stream", "tools", "embed", "vision", "json"}

    async def refresh_catalog(self, api_key: str) -> None:
        try:
            response = await self.http.get(
                f"{OPENROUTER_BASE}/models",
                headers={"Authorization": f"Bearer {api_key}", **APP_HEADERS},
                timeout=30,
            )
        except Exception as exc:
            raise classify_transport_error(exc, self.name) from exc
        if response.status_code != 200:
            raise classify_http_error(response, self.name)
        data = response.json().get("data", [])
        tagged: list[dict] = []
        for raw in data:
            entry = dict(raw)
            entry["tier"] = classify_tier(raw)
            tagged.append(entry)
        self.catalog = tagged

    async def stream_chat(
        self,
        request: ChatRequest,
        api_key: str,
        provider_model_id: str,
    ) -> AsyncIterator[ChatResponseChunk]:
        if request.stream:
            async for chunk in stream_chat_openai_compatible(
                self.http, request, api_key, provider_model_id,
                OPENROUTER_BASE, self.name, extra_headers=APP_HEADERS,
            ):
                yield chunk
        else:
            async for chunk in chat_openai_compatible_nonstream(
                self.http, request, api_key, provider_model_id,
                OPENROUTER_BASE, self.name, extra_headers=APP_HEADERS,
            ):
                yield chunk

    async def embed(
        self,
        request: EmbeddingRequest,
        api_key: str,
        provider_model_id: str,
    ) -> EmbeddingResponse:
        return await embed_openai_compatible(
            self.http, request, api_key, provider_model_id,
            OPENROUTER_BASE, self.name, extra_headers=APP_HEADERS,
        )
