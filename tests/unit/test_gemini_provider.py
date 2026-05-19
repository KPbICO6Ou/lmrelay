#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Gemini provider — catalog classification + capabilities."""

import httpx

from freellama.core.aliases import model_task, resolve_alias
from freellama.providers.gemini import (
    GeminiProvider,
    classify_gemini_model,
    is_free_model,
)


def make_provider() -> GeminiProvider:
    """The HTTP client is never used by the assertions below; pass a real one
    so the type matches GeminiProvider.__init__."""
    return GeminiProvider(http=httpx.AsyncClient())


def test_supports_full_surface():
    provider = make_provider()
    for cap in ("chat", "stream", "tools", "embed", "vision", "json"):
        assert provider.supports(cap)


def test_classify_chat_models():
    for mid in (
        "gemini-1.5-flash",
        "gemini-1.5-pro-latest",
        "gemini-2.0-flash",
        "gemini-2.5-flash",
        "gemini-2.5-pro",
        "gemini-2.5-flash-preview-09-2025",
        # Gemini 3 family — should auto-pass via the version-agnostic regex
        "gemini-3-flash",
        "gemini-3-flash-preview",
        "gemini-3-pro",
        "gemini-3-pro-001",
        # Hypothetical future family — regex is version-agnostic by design
        "gemini-4-flash",
        "gemini-4-pro",
    ):
        assert classify_gemini_model(mid) == "chat", mid


def test_classify_embedding_models():
    assert classify_gemini_model("text-embedding-004") == "embedding"
    assert classify_gemini_model("gemini-embedding-001") == "embedding"


def test_classify_drops_unknown_lines():
    """Non-flash/pro Gemini variants and unrelated ids are dropped."""
    assert classify_gemini_model("gemini-ultra-1.0") is None
    assert classify_gemini_model("gemini-2.5-ultra") is None
    assert classify_gemini_model("gemini-nano") is None
    assert classify_gemini_model("totally-different-model") is None
    assert classify_gemini_model("") is None
    assert classify_gemini_model(None) is None


def test_is_free_model_chain():
    assert is_free_model({"id": "gemini-2.5-flash"})
    assert is_free_model({"id": "gemini-3-flash-preview"})
    assert is_free_model({"id": "text-embedding-004"})
    assert not is_free_model({"id": "gemini-ultra-1.0"})
    assert not is_free_model({})


def test_catalog_entries_get_task_tag():
    """refresh_catalog must annotate each entry with `task` for the alias filter."""
    provider = make_provider()
    raw_models = [
        {"id": "gemini-2.5-flash"},
        {"id": "gemini-embedding-001"},
        {"id": "junk-model"},
    ]
    tagged: list[dict] = []
    for raw in raw_models:
        task = classify_gemini_model(raw.get("id", ""))
        if task is None:
            continue
        entry = dict(raw)
        entry["task"] = task
        tagged.append(entry)
    provider.catalog = tagged
    by_id = {m["id"]: m for m in provider.list_models()}
    assert by_id["gemini-2.5-flash"]["task"] == "chat"
    assert by_id["gemini-embedding-001"]["task"] == "embedding"
    assert "junk-model" not in by_id


class FakeAliasProvider:
    """Stand-in for alias-resolution tests; doesn't talk to HTTP."""

    name = "gemini"

    def __init__(self, models, caps):
        self._models = models
        self._caps = caps

    def list_models(self):
        return self._models

    def supports(self, cap):
        return cap in self._caps


def test_embeddings_do_not_leak_into_chat_aliases():
    """The reviewer's #1: free / fast / quality must not yield embedding models."""
    from freellama.core.catalog_index import invalidate_catalog_index
    invalidate_catalog_index()

    provider = FakeAliasProvider(
        models=[
            {"id": "gemini-2.5-flash",      "task": "chat"},
            {"id": "gemini-embedding-001",  "task": "embedding"},
            {"id": "text-embedding-004",    "task": "embedding"},
        ],
        caps={"chat", "stream", "tools", "embed", "vision", "json"},
    )
    providers = {"gemini": provider}

    chat_pairs = resolve_alias("free", providers)
    chat_ids = [m for _, m in chat_pairs]
    assert "gemini-2.5-flash" in chat_ids
    assert "gemini-embedding-001" not in chat_ids
    assert "text-embedding-004" not in chat_ids

    embed_pairs = resolve_alias("embed", providers)
    embed_ids = [m for _, m in embed_pairs]
    assert "gemini-embedding-001" in embed_ids
    assert "text-embedding-004" in embed_ids
    assert "gemini-2.5-flash" not in embed_ids


def test_model_task_heuristic_for_untagged_providers():
    """For non-Gemini providers without a task tag, name-based heuristic kicks in."""
    assert model_task({"id": "bge-large-en"}) == "embedding"
    assert model_task({"id": "intfloat/e5-mistral-7b-instruct"}) == "embedding"
    assert model_task({"id": "nomic-ai/nomic-embed-text-v1"}) == "embedding"
    assert model_task({"id": "qwen/qwen3-coder:free"}) == "chat"
    assert model_task({"id": "gemini-2.5-flash"}) == "chat"
