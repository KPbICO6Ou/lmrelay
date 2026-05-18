#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Three forms of model resolution."""

from freellama.core.model_resolver import resolve_model_name


class FakeProvider:
    def __init__(self, name, models, caps=None):
        self.name = name
        self._models = models
        self._caps = caps or {"chat", "stream"}

    def list_models(self):
        return self._models

    def supports(self, cap):
        return cap in self._caps


def test_pass_through_with_provider_prefix():
    providers = {"openrouter": FakeProvider("openrouter", [{"id": "qwen/qwen3-coder:free"}])}
    result = list(resolve_model_name("openrouter/qwen/qwen3-coder:free", providers))
    assert ("openrouter", "qwen/qwen3-coder:free") in result


def test_ollama_short_name_to_provider_model():
    providers = {
        "openrouter": FakeProvider("openrouter",
            [{"id": "meta-llama/llama-3.3-70b-instruct:free"}]),
        "groq": FakeProvider("groq", [{"id": "llama-3.3-70b-versatile"}]),
    }
    result = list(resolve_model_name("llama3", providers))
    pairs = [(p, m) for p, m in result]
    assert ("openrouter", "meta-llama/llama-3.3-70b-instruct:free") in pairs
    assert ("groq", "llama-3.3-70b-versatile") in pairs


def test_virtual_alias_free():
    providers = {
        "openrouter": FakeProvider("openrouter",
            [{"id": "qwen/qwen3-coder:free"}], caps={"chat", "stream", "tools"}),
        "groq":       FakeProvider("groq", [{"id": "llama-3.3-70b-versatile"}]),
    }
    result = list(resolve_model_name("free", providers))
    assert ("openrouter", "qwen/qwen3-coder:free") in result
    assert ("groq", "llama-3.3-70b-versatile") in result


def test_coding_alias_filters_by_keyword():
    providers = {
        "openrouter": FakeProvider("openrouter",
            [
                {"id": "qwen/qwen3-coder:free"},
                {"id": "meta-llama/llama-3.3-70b-instruct:free"},
            ],
            caps={"chat", "stream", "tools"}),
    }
    result = list(resolve_model_name("coding", providers))
    pairs = [m for _, m in result]
    assert "qwen/qwen3-coder:free" in pairs
    assert "meta-llama/llama-3.3-70b-instruct:free" not in pairs


def test_vision_alias_requires_vision_capability():
    no_vision = FakeProvider("groq", [{"id": "llava"}], caps={"chat", "stream"})
    vision_one = FakeProvider("openrouter", [{"id": "qwen/qwen2.5-vl-72b:free"}],
                              caps={"chat", "stream", "vision"})
    result = list(resolve_model_name("vision", {"openrouter": vision_one, "groq": no_vision}))
    assert ("openrouter", "qwen/qwen2.5-vl-72b:free") in result
    assert all(p != "groq" for p, _ in result)


def test_unknown_short_name_yields_nothing():
    providers = {"openrouter": FakeProvider("openrouter", [])}
    result = list(resolve_model_name("totally-unknown-shortname", providers))
    assert result == []
