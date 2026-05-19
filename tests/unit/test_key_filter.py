#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""KeyEntry model-allow-list filter + router integration."""

import textwrap
from pathlib import Path

from freellama.core.keys import KeyEntry, KeyRing
from freellama.core.router import build_candidate_chain


def write(path: Path, text: str) -> None:
    path.write_text(textwrap.dedent(text), encoding="utf-8")


def test_allows_model_no_filter_means_all():
    entry = KeyEntry(api_key="k1")
    assert entry.allows_model("anything") is True
    assert entry.allows_model("gemini-2.5-pro") is True


def test_allows_model_exact_match():
    entry = KeyEntry(api_key="k1", models_allow=("qwen/qwen3-coder:free",))
    assert entry.allows_model("qwen/qwen3-coder:free") is True
    assert entry.allows_model("qwen/qwen3-coder") is False


def test_allows_model_wildcard_suffix():
    entry = KeyEntry(api_key="k1", models_allow=("*:free",))
    assert entry.allows_model("qwen/qwen3-coder:free") is True
    assert entry.allows_model("meta-llama/llama-3:free") is True
    assert entry.allows_model("openai/gpt-4o") is False


def test_allows_model_family_prefix():
    entry = KeyEntry(api_key="k1", models_allow=("meta-llama/*",))
    assert entry.allows_model("meta-llama/llama-3.3-70b") is True
    assert entry.allows_model("qwen/qwen3") is False


def test_allows_model_multiple_patterns():
    entry = KeyEntry(api_key="k1", models_allow=("*:free", "gemini-2.5-*"))
    assert entry.allows_model("qwen/qwen3-coder:free") is True
    assert entry.allows_model("gemini-2.5-pro") is True
    assert entry.allows_model("openai/gpt-4o") is False


def test_allows_model_case_sensitive():
    entry = KeyEntry(api_key="k1", models_allow=("Llama*",))
    assert entry.allows_model("Llama-3.3") is True
    assert entry.allows_model("llama-3.3") is False


def test_from_env_parses_models_field(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FREELLAMA_HOME", str(tmp_path / "home"))
    write(tmp_path / "freellama.toml", """
        [provider.openrouter]
        [[provider.openrouter.keys]]
        api_key = "or-free"
        label   = "free-only"
        models  = ["*:free"]

        [[provider.openrouter.keys]]
        api_key = "or-any"
        label   = "any-model"
    """)

    ring = KeyRing.from_env(env={})
    entries = ring.get_entries("openrouter")
    assert len(entries) == 2

    free_only = ring.find_entry("openrouter", "or-free")
    any_model = ring.find_entry("openrouter", "or-any")
    assert free_only.label == "free-only"
    assert free_only.models_allow == ("*:free",)
    assert any_model.label == "any-model"
    assert any_model.models_allow == ()


class FakeProvider:
    name = "fake"

    def __init__(self, models, caps=None):
        self._models = models
        self._caps = caps or {"chat", "stream"}

    def list_models(self):
        return self._models

    def supports(self, cap):
        return cap in self._caps


def test_chain_filters_by_key_allow_list():
    """A key with models=[meta-llama/*] should NOT receive qwen requests."""
    provider = FakeProvider(
        models=[
            {"id": "meta-llama/llama-3.3-70b-instruct:free"},
            {"id": "qwen/qwen3-coder:free"},
        ],
    )
    providers = {"openrouter": provider}
    key_ring = KeyRing(entries_by_provider={
        "openrouter": [
            KeyEntry(api_key="k-meta",  models_allow=("meta-llama/*",)),
            KeyEntry(api_key="k-qwen",  models_allow=("qwen/*",)),
            KeyEntry(api_key="k-any",   models_allow=()),
        ],
    })

    chain_meta = build_candidate_chain(
        "openrouter/meta-llama/llama-3.3-70b-instruct:free",
        providers, key_ring, "chat",
    )
    keys_for_meta = {k for _, k, _ in chain_meta}
    assert "k-meta" in keys_for_meta
    assert "k-any" in keys_for_meta
    assert "k-qwen" not in keys_for_meta

    chain_qwen = build_candidate_chain(
        "openrouter/qwen/qwen3-coder:free",
        providers, key_ring, "chat",
    )
    keys_for_qwen = {k for _, k, _ in chain_qwen}
    assert "k-qwen" in keys_for_qwen
    assert "k-any" in keys_for_qwen
    assert "k-meta" not in keys_for_qwen


def test_chain_empty_when_no_key_matches():
    provider = FakeProvider(models=[{"id": "openai/gpt-4o"}])
    providers = {"openrouter": provider}
    key_ring = KeyRing(entries_by_provider={
        "openrouter": [
            KeyEntry(api_key="k-free-only", models_allow=("*:free",)),
        ],
    })
    chain = build_candidate_chain("openrouter/openai/gpt-4o", providers, key_ring, "chat")
    assert chain == []
