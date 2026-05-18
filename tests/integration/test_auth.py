#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Bearer-token middleware: enforced on /api/*, open on /health."""

from fastapi.testclient import TestClient

from freellama.core.cooldown import CooldownMatrix
from freellama.core.health import HealthTracker
from freellama.core.keys import KeyRing
from freellama.core.types import ChatResponseChunk


def test_auth_enforced_on_api(monkeypatch, tmp_path):
    monkeypatch.setenv("FREELLAMA_HOME", str(tmp_path))
    monkeypatch.setenv("FREELLAMA_TOKEN", "secret-xyz")

    from freellama.server.app import build_app
    from tests.integration.conftest import StubProvider

    stub = StubProvider()
    stub.script = [ChatResponseChunk(delta_text="ok", finish_reason="stop")]

    app = build_app()
    with TestClient(app) as tc:
        app.state.providers = {"stub": stub}
        app.state.key_ring = KeyRing(keys_by_provider={"stub": ["k"]})
        app.state.cooldown = CooldownMatrix()
        app.state.health = HealthTracker(window_size=10, storage_path=tmp_path / "h.json")

        unauth = tc.get("/api/tags")
        assert unauth.status_code == 401
        ok = tc.get("/health")
        assert ok.status_code == 200
        with_auth = tc.get("/api/tags", headers={"Authorization": "Bearer secret-xyz"})
        assert with_auth.status_code == 200
        wrong = tc.get("/api/tags", headers={"Authorization": "Bearer wrong"})
        assert wrong.status_code == 401
