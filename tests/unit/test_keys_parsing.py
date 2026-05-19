#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""collect_keys_with_prefix and KeyRing."""

from freellama.core.keys import KeyRing, collect_keys_with_prefix, mask_key


def test_single_primary_key():
    env = {"OPENROUTER_API_KEY": "primary"}
    assert collect_keys_with_prefix("OPENROUTER_API_KEY", env=env) == ["primary"]


def test_numbered_keys_in_order():
    env = {
        "OPENROUTER_API_KEY":    "k1",
        "OPENROUTER_API_KEY_2":  "k2",
        "OPENROUTER_API_KEY_3":  "k3",
    }
    assert collect_keys_with_prefix("OPENROUTER_API_KEY", env=env) == ["k1", "k2", "k3"]


def test_only_numbered_no_primary():
    env = {"GROQ_API_KEY_2": "b", "GROQ_API_KEY_5": "e"}
    assert collect_keys_with_prefix("GROQ_API_KEY", env=env) == ["b", "e"]


def test_empty_values_skipped():
    env = {"GROQ_API_KEY": "", "GROQ_API_KEY_2": "real"}
    assert collect_keys_with_prefix("GROQ_API_KEY", env=env) == ["real"]


def test_non_numeric_suffix_ignored():
    env = {"GROQ_API_KEY": "p", "GROQ_API_KEY_DEV": "ignored"}
    assert collect_keys_with_prefix("GROQ_API_KEY", env=env) == ["p"]


def test_keyring_from_env():
    env = {"OPENROUTER_API_KEY": "or1", "GROQ_API_KEY": "g1", "GROQ_API_KEY_2": "g2"}
    ring = KeyRing.from_env(env=env)
    assert "openrouter" in ring.providers_with_keys()
    assert "groq" in ring.providers_with_keys()
    assert ring.get("groq") == ["g1", "g2"]
    assert ring.total_key_count() == 3


def test_mask_key():
    assert mask_key("sk-abcd1234") == "…1234"
    assert mask_key("") == "<empty>"
    assert mask_key("xy") == "…xy"


def test_ollama_backend_url_adds_empty_key():
    env = {"OLLAMA_BACKEND_URL": "http://127.0.0.1:11435"}
    ring = KeyRing.from_env(env=env)
    assert ring.get("ollama_backend") == [""]


def test_gemini_key_is_recognised():
    env = {"GEMINI_API_KEY": "AIzaPrimary", "GEMINI_API_KEY_2": "AIzaSecondary"}
    ring = KeyRing.from_env(env=env)
    assert "gemini" in ring.providers_with_keys()
    assert ring.get("gemini") == ["AIzaPrimary", "AIzaSecondary"]
