#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Provider abstract base. All providers translate canonical -> their HTTP API."""

import abc
from collections.abc import AsyncIterator

# Local imports
from freellama.core.provider_filter import ProviderFilter
from freellama.core.types import (
    ChatRequest,
    ChatResponseChunk,
    EmbeddingRequest,
    EmbeddingResponse,
)


class BaseProvider(abc.ABC):
    """One provider = one upstream HTTP API. Pure adapter — no failover logic.

    `catalog` holds the raw upstream catalog (annotated with `tier`).
    `list_models()` returns the subset that `filter.allows()` keeps —
    this is what the router and CLI see. Subclasses populate
    `self.catalog` in `refresh_catalog` and can leave `list_models`
    untouched; the default implementation does the right thing.
    """

    name: str = "base"

    def __init__(self) -> None:
        self.catalog: list[dict] = []
        self.filter: ProviderFilter = ProviderFilter()

    def set_filter(self, filter_: ProviderFilter) -> None:
        self.filter = filter_

    def list_models(self) -> list[dict]:
        return [m for m in self.catalog if self.filter.allows(m)]

    def list_all_models(self) -> list[dict]:
        """Raw catalog without the filter — used by `freellama list --all`."""
        return list(self.catalog)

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
