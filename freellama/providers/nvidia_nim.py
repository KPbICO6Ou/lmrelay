#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""NVIDIA NIM (api.nvidia.com) — OpenAI-compatible."""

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

NVIDIA_BASE = "https://integrate.api.nvidia.com/v1"


class NvidiaNimProvider(BaseProvider):
    name = "nvidia_nim"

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
                f"{NVIDIA_BASE}/models",
                headers={"Authorization": f"Bearer {api_key}"},
                timeout=30,
            )
        except Exception as exc:
            raise classify_transport_error(exc, self.name) from exc
        if response.status_code != 200:
            raise classify_http_error(response, self.name)
        data = response.json().get("data", [])
        self.catalog = list(data)

    async def stream_chat(
        self,
        request: ChatRequest,
        api_key: str,
        provider_model_id: str,
    ) -> AsyncIterator[ChatResponseChunk]:
        if request.stream:
            async for chunk in stream_chat_openai_compatible(
                self.http, request, api_key, provider_model_id, NVIDIA_BASE, self.name,
            ):
                yield chunk
        else:
            async for chunk in chat_openai_compatible_nonstream(
                self.http, request, api_key, provider_model_id, NVIDIA_BASE, self.name,
            ):
                yield chunk

    async def embed(
        self,
        request: EmbeddingRequest,
        api_key: str,
        provider_model_id: str,
    ) -> EmbeddingResponse:
        return await embed_openai_compatible(
            self.http, request, api_key, provider_model_id, NVIDIA_BASE, self.name,
        )
