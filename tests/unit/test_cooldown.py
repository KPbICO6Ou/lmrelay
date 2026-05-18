#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Cooldown matrix semantics."""

import time

from freellama.core.cooldown import CooldownMatrix
from freellama.core.errors import ErrorClass


def test_mark_then_cooling():
    matrix = CooldownMatrix()
    matrix.mark("groq", "k1", ErrorClass.RATE_LIMIT)
    assert matrix.is_cooling("groq", "k1")


def test_unmarked_not_cooling():
    matrix = CooldownMatrix()
    assert not matrix.is_cooling("groq", "k1")


def test_model_not_found_does_not_cool():
    matrix = CooldownMatrix()
    matrix.mark("openrouter", "k1", ErrorClass.MODEL_NOT_FOUND)
    assert not matrix.is_cooling("openrouter", "k1")


def test_auth_cools_forever():
    matrix = CooldownMatrix()
    matrix.mark("groq", "bad-key", ErrorClass.AUTH)
    assert matrix.is_cooling("groq", "bad-key")
    pairs = matrix.cooling_pairs()
    assert any(p[0] == "groq" and p[1] == "bad-key" for p in pairs)


def test_expiration(monkeypatch):
    matrix = CooldownMatrix()
    matrix.mark("groq", "k1", ErrorClass.RATE_LIMIT)
    real_monotonic = time.monotonic
    monkeypatch.setattr(
        "freellama.core.cooldown.time.monotonic",
        lambda: real_monotonic() + 10_000,
    )
    assert not matrix.is_cooling("groq", "k1")


def test_clear():
    matrix = CooldownMatrix()
    matrix.mark("groq", "k1", ErrorClass.RATE_LIMIT)
    matrix.mark("openrouter", "k2", ErrorClass.RATE_LIMIT)
    matrix.clear(provider="groq")
    assert not matrix.is_cooling("groq", "k1")
    assert matrix.is_cooling("openrouter", "k2")
    matrix.clear()
    assert not matrix.is_cooling("openrouter", "k2")
