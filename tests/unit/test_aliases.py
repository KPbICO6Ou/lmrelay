#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ALIASES table + resolve_alias keyword and capability filters."""

from freellama.core.aliases import ALIASES, resolve_alias


class FakeProvider:
    def __init__(self, name, models, caps):
        self.name = name
        self._models = models
        self._caps = caps

    def list_models(self):
        return self._models

    def supports(self, cap):
        return cap in self._caps


def test_known_aliases_present():
    for key in ("free", "fast", "quality", "coding", "vision", "embed"):
        assert key in ALIASES


def test_coding_requires_tools_capability():
    no_tools = FakeProvider("groq", [{"id": "qwen3-coder"}], caps={"chat", "stream"})
    with_tools = FakeProvider("openrouter", [{"id": "qwen/qwen3-coder:free"}],
                              caps={"chat", "stream", "tools"})
    result = resolve_alias("coding", {"openrouter": with_tools, "groq": no_tools})
    assert ("openrouter", "qwen/qwen3-coder:free") in result
    assert all(p != "groq" for p, _ in result)


def test_embed_filters_to_embedding_models():
    provider = FakeProvider(
        "openrouter",
        [{"id": "qwen/qwen3-coder:free"}, {"id": "bge-large-en"}],
        caps={"chat", "stream", "embed"},
    )
    result = resolve_alias("embed", {"openrouter": provider})
    pairs = [m for _, m in result]
    assert "bge-large-en" in pairs
    assert "qwen/qwen3-coder:free" not in pairs


def test_unknown_alias_returns_empty():
    assert resolve_alias("nonexistent", {}) == []
