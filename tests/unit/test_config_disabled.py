#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""parse_disabled_providers + load_config wiring."""


from freellama.config import load_config, parse_disabled_providers


def test_empty_input_returns_empty_set():
    assert parse_disabled_providers("") == frozenset()
    assert parse_disabled_providers("   ") == frozenset()


def test_single_name():
    assert parse_disabled_providers("groq") == frozenset({"groq"})


def test_multiple_names_with_whitespace_and_case():
    assert parse_disabled_providers("groq, Cerebras , huggingface") == frozenset(
        {"groq", "cerebras", "huggingface"}
    )


def test_load_config_reads_disabled_env(monkeypatch, tmp_path):
    monkeypatch.setenv("FREELLAMA_HOME", str(tmp_path))
    monkeypatch.setenv("FREELLAMA_DISABLED_PROVIDERS", "cloudflare_wai,huggingface")
    config = load_config()
    assert "cloudflare_wai" in config.disabled_providers
    assert "huggingface" in config.disabled_providers
    assert "groq" not in config.disabled_providers


def test_load_config_default_disabled_is_empty(monkeypatch, tmp_path):
    monkeypatch.setenv("FREELLAMA_HOME", str(tmp_path))
    monkeypatch.delenv("FREELLAMA_DISABLED_PROVIDERS", raising=False)
    config = load_config()
    assert config.disabled_providers == frozenset()
