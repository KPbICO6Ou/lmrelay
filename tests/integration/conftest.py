#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Integration-test fixtures: TestClient + injected fake provider."""


import pytest
from fastapi.testclient import TestClient

from freellama.core.cooldown import CooldownMatrix
from freellama.core.health import HealthTracker
from freellama.core.keys import KeyRing
from freellama.core.types import ChatResponseChunk, EmbeddingResponse
from freellama.providers.base import BaseProvider


class StubProvider(BaseProvider):
    name = "stub"

    def __init__(self):
        self.calls: list[dict] = []
        self.script: list[ChatResponseChunk] = []
        self._models = [{"id": "stub-model"}]

    def list_models(self):
        return self._models

    def supports(self, cap):
        return cap in {"chat", "stream", "tools", "embed", "vision", "json"}

    async def stream_chat(self, request, api_key, provider_model_id):
        self.calls.append({"model": provider_model_id, "stream": request.stream})
        for chunk in self.script:
            yield chunk

    async def embed(self, request, api_key, provider_model_id):
        return EmbeddingResponse(model=provider_model_id, embeddings=[[0.1, 0.2]])


@pytest.fixture
def stub_provider():
    return StubProvider()


@pytest.fixture
def client(stub_provider, monkeypatch, tmp_path):
    """Build the FastAPI app, replace providers with a single stub."""
    monkeypatch.setenv("FREELLAMA_HOME", str(tmp_path))
    monkeypatch.setenv("OPENROUTER_API_KEY", "key-1")
    monkeypatch.delenv("FREELLAMA_TOKEN", raising=False)

    from freellama.server.app import build_app
    app = build_app()

    with TestClient(app) as tc:
        app.state.providers = {"stub": stub_provider}
        app.state.key_ring = KeyRing(keys_by_provider={"stub": ["key-1"]})
        app.state.cooldown = CooldownMatrix()
        app.state.health = HealthTracker(window_size=10, storage_path=tmp_path / "h.json")
        yield tc, stub_provider
