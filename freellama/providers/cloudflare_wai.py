#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Cloudflare Workers AI — uses an OpenAI-compatible gateway under /v1."""

import logging
import os
from collections.abc import AsyncIterator

import httpx

# Local imports
from freellama.core.errors import CanonicalError, ErrorClass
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


def base_url_for_account(account_id: str) -> str:
    return f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1"


class CloudflareWaiProvider(BaseProvider):
    name = "cloudflare_wai"

    def __init__(self, http: httpx.AsyncClient):
        self.http = http
        self.catalog: list[dict] = []
        self._account_id: str | None = os.getenv("CLOUDFLARE_ACCOUNT_ID") or None

    def supports(self, capability: str) -> bool:
        return capability in {"chat", "stream", "embed", "json"}

    def list_models(self) -> list[dict]:
        return list(self.catalog)

    def _require_account(self) -> str:
        account = self._account_id or os.getenv("CLOUDFLARE_ACCOUNT_ID")
        if not account:
            raise CanonicalError(
                ErrorClass.AUTH, None,
                "cloudflare_wai: CLOUDFLARE_ACCOUNT_ID env var is required",
            )
        return account

    async def refresh_catalog(self, api_key: str) -> None:
        try:
            account = self._require_account()
        except CanonicalError:
            self.catalog = []
            return
        url = f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/models/search"
        try:
            response = await self.http.get(
                url,
                params={"task": "Text Generation", "per_page": 100},
                headers={"Authorization": f"Bearer {api_key}"},
                timeout=30,
            )
        except Exception as exc:
            raise classify_transport_error(exc, self.name) from exc
        if response.status_code != 200:
            raise classify_http_error(response, self.name)
        result = response.json().get("result", []) or []
        self.catalog = [{"id": m.get("name"), "description": m.get("description", "")} for m in result if m.get("name")]

    async def stream_chat(
        self,
        request: ChatRequest,
        api_key: str,
        provider_model_id: str,
    ) -> AsyncIterator[ChatResponseChunk]:
        base = base_url_for_account(self._require_account())
        if request.stream:
            async for chunk in stream_chat_openai_compatible(
                self.http, request, api_key, provider_model_id, base, self.name,
            ):
                yield chunk
        else:
            async for chunk in chat_openai_compatible_nonstream(
                self.http, request, api_key, provider_model_id, base, self.name,
            ):
                yield chunk

    async def embed(
        self,
        request: EmbeddingRequest,
        api_key: str,
        provider_model_id: str,
    ) -> EmbeddingResponse:
        base = base_url_for_account(self._require_account())
        return await embed_openai_compatible(
            self.http, request, api_key, provider_model_id, base, self.name,
        )
