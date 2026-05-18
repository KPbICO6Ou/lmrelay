#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""HealthTracker window + persistence."""

from freellama.core.health import HealthTracker


def test_neutral_for_new_pair(tmp_path):
    tracker = HealthTracker(window_size=10, storage_path=tmp_path / "h.json")
    assert tracker.score("groq", "k1") == 0.5


def test_window_rolls(tmp_path):
    tracker = HealthTracker(window_size=4, storage_path=tmp_path / "h.json")
    for _ in range(4):
        tracker.record("groq", "k1", True)
    assert tracker.score("groq", "k1") == 1.0
    tracker.record("groq", "k1", False)
    assert tracker.score("groq", "k1") == 0.75


def test_persist_roundtrip(tmp_path):
    path = tmp_path / "h.json"
    a = HealthTracker(window_size=4, storage_path=path)
    a.record("groq", "k1", True)
    a.record("groq", "k1", False)
    a.flush()
    b = HealthTracker.load(path, window_size=4)
    assert b.sample_count("groq", "k1") == 2
    assert b.score("groq", "k1") == 0.5


def test_truncate_to_window_on_load(tmp_path):
    path = tmp_path / "h.json"
    big = HealthTracker(window_size=100, storage_path=path)
    for _ in range(100):
        big.record("groq", "k1", True)
    big.flush()
    smaller = HealthTracker.load(path, window_size=10)
    assert smaller.sample_count("groq", "k1") == 10
