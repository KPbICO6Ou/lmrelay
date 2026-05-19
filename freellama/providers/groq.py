#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Groq provider — OpenAI-compatible, very low TTFT, no embed."""

import logging
from collections.abc import AsyncIterator

import httpx

# Local imports
from freellama.core.types import ChatRequest, ChatResponseChunk
from freellama.providers.base import BaseProvider
from freellama.providers.openai_compat import (
    chat_openai_compatible_nonstream,
    classify_http_error,
    classify_transport_error,
    stream_chat_openai_compatible,
)

logger = logging.getLogger(__name__)

GROQ_BASE = "https://api.groq.com/openai/v1"


class GroqProvider(BaseProvider):
    name = "groq"

    def __init__(self, http: httpx.AsyncClient):
        super().__init__()
        self.http = http

    def supports(self, capability: str) -> bool:
        return capability in {"chat", "stream", "tools", "json"}

    async def refresh_catalog(self, api_key: str) -> None:
        try:
            response = await self.http.get(
                f"{GROQ_BASE}/models",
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
            if not raw.get("active", True):
                continue
            entry = dict(raw)
            entry["tier"] = "free"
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
                self.http, request, api_key, provider_model_id, GROQ_BASE, self.name,
            ):
                yield chunk
        else:
            async for chunk in chat_openai_compatible_nonstream(
                self.http, request, api_key, provider_model_id, GROQ_BASE, self.name,
            ):
                yield chunk
