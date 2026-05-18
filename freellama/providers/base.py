#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Provider abstract base. All providers translate canonical -> their HTTP API."""

import abc
from collections.abc import AsyncIterator

# Local imports
from freellama.core.types import (
    ChatRequest,
    ChatResponseChunk,
    EmbeddingRequest,
    EmbeddingResponse,
)


class BaseProvider(abc.ABC):
    """One provider = one upstream HTTP API. Pure adapter — no failover logic."""

    name: str = "base"

    @abc.abstractmethod
    def list_models(self) -> list[dict]:
        """Return cached list of free models. Refresh via `refresh_catalog`."""

    async def refresh_catalog(self, api_key: str) -> None:
        """Fetch the current free-tier catalog from upstream."""

    @abc.abstractmethod
    def stream_chat(
        self,
        request: ChatRequest,
        api_key: str,
        provider_model_id: str,
    ) -> AsyncIterator[ChatResponseChunk]:
        """Yield canonical chunks. Raise CanonicalError on failure BEFORE first chunk."""

    async def embed(
        self,
        request: EmbeddingRequest,
        api_key: str,
        provider_model_id: str,
    ) -> EmbeddingResponse:
        """Synchronous embedding request. Default: not supported."""
        raise NotImplementedError(f"{self.name}: embed not supported")

    def supports(self, capability: str) -> bool:
        """capability in {'chat', 'stream', 'tools', 'embed', 'vision', 'json'}."""
        return capability in {"chat", "stream"}
