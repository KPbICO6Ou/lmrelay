#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""cmd_ping helpers (no real network)."""

from collections.abc import AsyncIterator

import pytest

from freellama.cli.cmd_ping import (
    collect_first_chunk,
    inspect_provider,
    probe_provider,
)
from freellama.core.errors import CanonicalError, ErrorClass
from freellama.core.keys import KeyRing
from freellama.core.types import ChatRequest, ChatResponseChunk


class FakeProvider:
    def __init__(self, models, behaviour):
        self._models = models
        self.behaviour = behaviour

    def list_models(self):
        return self._models

    async def stream_chat(self, request, api_key, model_id) -> AsyncIterator[ChatResponseChunk]:
        outcome = self.behaviour(api_key, model_id)
        if isinstance(outcome, Exception):
            raise outcome
        for text in outcome:
            yield ChatResponseChunk(delta_text=text)
        yield ChatResponseChunk(delta_text="", finish_reason="stop")


def test_inspect_provider_disabled_explicit():
    ring = KeyRing(keys_by_provider={"groq": ["k"]})
    row = inspect_provider("groq", providers={}, key_ring=ring, disabled=frozenset({"groq"}))
    assert row["disabled"] is True
    assert row["enabled"] is False
    assert "disabled" in row["status_reason"].lower()


def test_inspect_provider_no_key():
    row = inspect_provider("groq", providers={}, key_ring=KeyRing(), disabled=frozenset())
    assert row["has_key"] is False
    assert row["enabled"] is False
    assert "no key" in row["status_reason"].lower()


def test_inspect_provider_enabled_when_key_and_not_disabled():
    ring = KeyRing(keys_by_provider={"groq": ["k1", "k2"]})
    row = inspect_provider("groq", providers={}, key_ring=ring, disabled=frozenset())
    assert row["enabled"] is True
    assert row["key_count"] == 2
    assert row["first_key"].endswith("k1")


@pytest.mark.asyncio
async def test_probe_provider_ok():
    provider = FakeProvider(
        models=[{"id": "m1"}],
        behaviour=lambda k, m: ["pong"],
    )
    result = await probe_provider(provider, "k1")
    assert result["probe_result"] == "ok"
    assert result["probe_model"] == "m1"
    assert "pong" in result["probe_detail"]
    assert result["probe_ms"] is not None


@pytest.mark.asyncio
async def test_probe_provider_no_catalog():
    provider = FakeProvider(models=[], behaviour=lambda k, m: ["x"])
    result = await probe_provider(provider, "k1")
    assert result["probe_result"] == "fail"
    assert result["probe_model"] is None


@pytest.mark.asyncio
async def test_probe_provider_failure():
    provider = FakeProvider(
        models=[{"id": "m1"}],
        behaviour=lambda k, m: CanonicalError(ErrorClass.AUTH, 401, "bad key"),
    )
    result = await probe_provider(provider, "k1")
    assert result["probe_result"] == "fail"
    assert "auth" in result["probe_detail"].lower()


@pytest.mark.asyncio
async def test_collect_first_chunk_concatenates_until_finish():
    provider = FakeProvider(
        models=[{"id": "m1"}],
        behaviour=lambda k, m: ["po", "ng"],
    )
    text = await collect_first_chunk(
        provider,
        ChatRequest(model="m1", messages=[], max_tokens=4, stream=False),
        "k1",
        "m1",
    )
    assert text == "pong"
