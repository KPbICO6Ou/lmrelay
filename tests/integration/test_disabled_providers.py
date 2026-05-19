#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""LMRELAY_DISABLED_PROVIDERS removes providers from app.state at lifespan."""

from fastapi.testclient import TestClient

from lmrelay.core.cooldown import CooldownMatrix
from lmrelay.core.health import HealthTracker
from lmrelay.core.keys import KeyRing


def test_disabled_providers_dropped(monkeypatch, tmp_path):
    monkeypatch.setenv("LMRELAY_HOME", str(tmp_path))
    monkeypatch.setenv("LMRELAY_DISABLED_PROVIDERS", "groq,cloudflare_wai")
    monkeypatch.setenv("OPENROUTER_API_KEY", "x")
    monkeypatch.setenv("GROQ_API_KEY", "y")

    from lmrelay.server.app import build_app
    app = build_app()
    with TestClient(app):
        app.state.cooldown = CooldownMatrix()
        app.state.health = HealthTracker(window_size=10, storage_path=tmp_path / "h.json")
        app.state.key_ring = KeyRing(keys_by_provider={"openrouter": ["x"], "groq": ["y"]})
        assert "openrouter" in app.state.providers
        assert "groq" not in app.state.providers
        assert "cloudflare_wai" not in app.state.providers
