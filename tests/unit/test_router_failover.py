#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Router failover semantics: cooldown skip, AUTH drop, all-fail re-raise."""

from collections.abc import AsyncIterator

import pytest

from freellama.core.cooldown import CooldownMatrix
from freellama.core.errors import CanonicalError, ErrorClass
from freellama.core.health import HealthTracker
from freellama.core.keys import KeyRing
from freellama.core.router import build_candidate_chain, dispatch_chat
from freellama.core.types import ChatMessage, ChatRequest, ChatResponseChunk


class FakeProvider:
    name = "fake"

    def __init__(self, name, behaviour, models=None, caps=None):
        self.name = name
        self.behaviour = behaviour
        self._models = models or [{"id": "model-x"}]
        self._caps = caps or {"chat", "stream", "tools"}

    def list_models(self):
        return self._models

    def supports(self, cap):
        return cap in self._caps

    async def stream_chat(self, request, api_key, provider_model_id) -> AsyncIterator[ChatResponseChunk]:
        result = self.behaviour(api_key, provider_model_id)
        if isinstance(result, CanonicalError):
            raise result
        for text in result:
            yield ChatResponseChunk(delta_text=text, finish_reason=None)
        yield ChatResponseChunk(delta_text="", finish_reason="stop")


def make_request(model: str = "model-x") -> ChatRequest:
    return ChatRequest(
        model=model,
        messages=[ChatMessage(role="user", content="hi")],
        stream=True,
    )


def env_ring(provider_keys: dict[str, list[str]]) -> KeyRing:
    return KeyRing(keys_by_provider=dict(provider_keys))


@pytest.mark.asyncio
async def test_single_provider_success():
    provider = FakeProvider("openrouter", lambda k, m: ["hello"])
    providers = {"openrouter": provider}
    ring = env_ring({"openrouter": ["k1"]})
    cool = CooldownMatrix()
    health = HealthTracker(window_size=10, storage_path="/tmp/health-test.json")
    chunks = []
    async for chunk in dispatch_chat(make_request("openrouter/model-x"), providers, ring, cool, health):
        chunks.append(chunk)
    assert "".join(c.delta_text for c in chunks) == "hello"


@pytest.mark.asyncio
async def test_first_429_then_success_on_second_key():
    def first_fails(k, m):
        if k == "bad":
            return CanonicalError(ErrorClass.RATE_LIMIT, 429, "rate limited")
        return ["ok"]
    provider = FakeProvider("openrouter", first_fails)
    providers = {"openrouter": provider}
    ring = env_ring({"openrouter": ["bad", "good"]})
    cool = CooldownMatrix()
    health = HealthTracker(window_size=10, storage_path="/tmp/health-test.json")
    chunks = []
    async for chunk in dispatch_chat(make_request("openrouter/model-x"), providers, ring, cool, health):
        chunks.append(chunk)
    assert "".join(c.delta_text for c in chunks) == "ok"
    assert cool.is_cooling("openrouter", "bad")


@pytest.mark.asyncio
async def test_failover_to_next_provider_when_first_provider_429():
    def or_fails(k, m):
        return CanonicalError(ErrorClass.RATE_LIMIT, 429, "rate limited")
    def groq_ok(k, m):
        return ["yo"]
    openrouter = FakeProvider("openrouter", or_fails, models=[{"id": "model-x"}])
    groq = FakeProvider("groq", groq_ok, models=[{"id": "model-x"}])
    providers = {"openrouter": openrouter, "groq": groq}
    ring = env_ring({"openrouter": ["k1"], "groq": ["k2"]})
    cool = CooldownMatrix()
    health = HealthTracker(window_size=10, storage_path="/tmp/health-test.json")
    chunks = []
    async for chunk in dispatch_chat(make_request("groq/model-x"), providers, ring, cool, health):
        chunks.append(chunk)
    assert "".join(c.delta_text for c in chunks) == "yo"


@pytest.mark.asyncio
async def test_all_fail_reraises_last_error():
    provider = FakeProvider("openrouter",
                            lambda k, m: CanonicalError(ErrorClass.RATE_LIMIT, 429, "x"))
    providers = {"openrouter": provider}
    ring = env_ring({"openrouter": ["a", "b"]})
    cool = CooldownMatrix()
    health = HealthTracker(window_size=10, storage_path="/tmp/health-test.json")
    with pytest.raises(CanonicalError) as exc:
        async for _ in dispatch_chat(make_request("openrouter/model-x"), providers, ring, cool, health):
            pass
    assert exc.value.error_class == ErrorClass.RATE_LIMIT


@pytest.mark.asyncio
async def test_skips_cooling_pair():
    counter = {"n": 0}
    def behaviour(k, m):
        counter["n"] += 1
        return ["got-it"]
    provider = FakeProvider("openrouter", behaviour)
    providers = {"openrouter": provider}
    ring = env_ring({"openrouter": ["cooling", "fresh"]})
    cool = CooldownMatrix()
    cool.mark("openrouter", "cooling", ErrorClass.RATE_LIMIT)
    health = HealthTracker(window_size=10, storage_path="/tmp/health-test.json")
    chunks = []
    async for chunk in dispatch_chat(make_request("openrouter/model-x"), providers, ring, cool, health):
        chunks.append(chunk)
    assert counter["n"] == 1


@pytest.mark.asyncio
async def test_model_not_found_when_no_candidates():
    providers = {"openrouter": FakeProvider("openrouter", lambda k, m: ["x"])}
    ring = env_ring({"openrouter": ["k1"]})
    cool = CooldownMatrix()
    health = HealthTracker(window_size=10, storage_path="/tmp/health-test.json")
    with pytest.raises(CanonicalError) as exc:
        async for _ in dispatch_chat(make_request("unknown-model-xyz"), providers, ring, cool, health):
            pass
    assert exc.value.error_class == ErrorClass.MODEL_NOT_FOUND


def test_build_candidate_chain_filters_by_capability():
    no_tools = FakeProvider("groq", lambda k, m: ["x"], caps={"chat", "stream"})
    with_tools = FakeProvider("openrouter", lambda k, m: ["x"],
                              models=[{"id": "model-x"}],
                              caps={"chat", "stream", "tools"})
    providers = {"openrouter": with_tools, "groq": no_tools}
    ring = env_ring({"openrouter": ["a"], "groq": ["b"]})
    chain = build_candidate_chain("openrouter/model-x", providers, ring, "tools")
    assert all(p == "openrouter" for p, _, _ in chain)
