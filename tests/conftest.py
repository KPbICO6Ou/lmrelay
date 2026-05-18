#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Shared pytest fixtures."""

import os
import tempfile
from pathlib import Path

import pytest


@pytest.fixture
def tmp_home(monkeypatch):
    """Isolate FREELLAMA_HOME under a tempdir for each test."""
    with tempfile.TemporaryDirectory() as d:
        path = Path(d)
        monkeypatch.setenv("FREELLAMA_HOME", str(path))
        yield path


@pytest.fixture
def clean_env(monkeypatch):
    """Strip provider env vars from os.environ for the duration of a test."""
    keys = [k for k in list(os.environ) if any(p in k for p in (
        "OPENROUTER", "GROQ", "NVIDIA_NIM", "HUGGINGFACE",
        "CEREBRAS", "CLOUDFLARE", "OLLAMA_BACKEND",
    ))]
    for k in keys:
        monkeypatch.delenv(k, raising=False)
    yield
