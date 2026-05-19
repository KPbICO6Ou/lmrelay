#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Google Gemini provider via the OpenAI-compatible endpoint.

Uses `generativelanguage.googleapis.com/v1beta/openai`, which exposes a
subset of the Gemini API in OpenAI shape: /chat/completions (stream +
non-stream), /embeddings, /models. Auth is `Authorization: Bearer <key>`,
same as the other OpenAI-compatible providers.

Reference: https://ai.google.dev/gemini-api/docs/openai
"""

import logging
import re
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

GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta/openai"


# Generation/version-agnostic policy: any `gemini-<N>[.<M>]-flash` or
# `gemini-<N>[.<M>]-pro`, with any trailing `-suffix` tokens (preview /
# -exp / dated builds like -001 / -latest). The catalog itself is built
# from /v1beta/openai/models — this regex is just a sanity filter, so
# new families (gemini-3, gemini-4, ...) come online without code edits.
#
# We deliberately do not pin a specific minor version: Google's policy is
# "flash and pro stay on the free tier", which has held across 1.5 → 2.5.
# If a future paid-only Ultra-style model is named gemini-X-pro, this
# pattern would over-accept; add an explicit deny-list then.
GEMINI_CHAT_RE = re.compile(
    r"^gemini-\d+(?:\.\d+)?-(?:flash|pro)(?:[-.][a-z0-9.+-]+)?$"
)


def classify_gemini_model(model_id: str) -> str | None:
    """Return 'chat', 'embedding', or None for a Gemini model id.

    Embeddings: any id containing 'embedding' or starting with
    'text-embedding-' (covers `text-embedding-004` and Google's
    `gemini-embedding-001`).
    Chat: anything matching GEMINI_CHAT_RE.
    Everything else is dropped from the catalog.
    """
    lower = (model_id or "").lower()
    if not lower:
        return None
    if "embedding" in lower or lower.startswith("text-embedding"):
        return "embedding"
    if GEMINI_CHAT_RE.match(lower):
        return "chat"
    return None


def is_free_model(model: dict) -> bool:
    """True when the model belongs to a recognised free-tier Gemini family.

    Both chat (flash/pro) and embedding families pass. The catalog entry
    gets a `task` tag in `refresh_catalog` so chat aliases never route
    to an embedding model.
    """
    return classify_gemini_model(model.get("id", "")) is not None


class GeminiProvider(BaseProvider):
    name = "gemini"

    def __init__(self, http: httpx.AsyncClient):
        self.http = http
        self.catalog: list[dict] = []

    def supports(self, capability: str) -> bool:
        return capability in {"chat", "stream", "tools", "embed", "vision", "json"}

    def list_models(self) -> list[dict]:
        return list(self.catalog)

    async def refresh_catalog(self, api_key: str) -> None:
        try:
            response = await self.http.get(
                f"{GEMINI_BASE}/models",
                headers={"Authorization": f"Bearer {api_key}"},
                timeout=30,
            )
        except Exception as exc:
            raise classify_transport_error(exc, self.name) from exc
        if response.status_code != 200:
            raise classify_http_error(response, self.name)
        data = response.json().get("data", [])
        tagged: list[dict] = []
        for raw in data:
            task = classify_gemini_model(raw.get("id", ""))
            if task is None:
                continue
            entry = dict(raw)
            entry["task"] = task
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
                self.http, request, api_key, provider_model_id, GEMINI_BASE, self.name,
            ):
                yield chunk
        else:
            async for chunk in chat_openai_compatible_nonstream(
                self.http, request, api_key, provider_model_id, GEMINI_BASE, self.name,
            ):
                yield chunk

    async def embed(
        self,
        request: EmbeddingRequest,
        api_key: str,
        provider_model_id: str,
    ) -> EmbeddingResponse:
        return await embed_openai_compatible(
            self.http, request, api_key, provider_model_id, GEMINI_BASE, self.name,
        )
