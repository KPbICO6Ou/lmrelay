#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""POST /admin/reload rebuilds key_ring/providers/cooldown without restart."""

import textwrap
from pathlib import Path

from fastapi.testclient import TestClient

from freellama.core.cooldown import CooldownMatrix
from freellama.core.errors import ErrorClass
from freellama.core.health import HealthTracker


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(text), encoding="utf-8")


def test_reload_picks_up_new_toml(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FREELLAMA_HOME", str(tmp_path / "home"))
    for var in ("FREELLAMA_TOKEN", "FREELLAMA_DISABLED_PROVIDERS",
                "OPENROUTER_API_KEY", "GROQ_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    write(tmp_path / "freellama.toml", """
        [provider.openrouter]
        [[provider.openrouter.keys]]
        api_key = "or-1"
    """)

    from freellama.server.app import build_app
    app = build_app()
    with TestClient(app) as tc:
        app.state.cooldown = CooldownMatrix()
        app.state.health = HealthTracker(window_size=10, storage_path=tmp_path / "h.json")

        first = tc.post("/admin/reload")
        assert first.status_code == 200
        body = first.json()
        assert body["status"] == "ok"
        assert "openrouter" in body["providers"]
        assert body["total_keys"] >= 1

        write(tmp_path / "freellama.toml", """
            [runtime]
            disabled_providers = ["openrouter"]

            [provider.openrouter]
            [[provider.openrouter.keys]]
            api_key = "or-1"

            [provider.groq]
            [[provider.groq.keys]]
            api_key = "g-1"
            [[provider.groq.keys]]
            api_key = "g-2"
        """)
        second = tc.post("/admin/reload")
        assert second.status_code == 200
        body = second.json()
        assert "openrouter" not in body["providers"]
        assert "groq" in body["providers"]
        assert "openrouter" in body["disabled_providers"]
        assert body["total_keys"] >= 2


def test_reload_clears_cooldown_state(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FREELLAMA_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("FREELLAMA_TOKEN", raising=False)
    write(tmp_path / "freellama.toml", """
        [provider.openrouter]
        [[provider.openrouter.keys]]
        api_key = "or-1"
    """)

    from freellama.server.app import build_app
    app = build_app()
    with TestClient(app) as tc:
        app.state.cooldown = CooldownMatrix()
        app.state.cooldown.mark("openrouter", "or-1", ErrorClass.RATE_LIMIT)
        assert app.state.cooldown.is_cooling("openrouter", "or-1")

        tc.post("/admin/reload")
        assert not app.state.cooldown.is_cooling("openrouter", "or-1")


def test_reload_requires_auth_when_token_set(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FREELLAMA_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("FREELLAMA_TOKEN", "secret")
    write(tmp_path / "freellama.toml", "")

    from freellama.server.app import build_app
    app = build_app()
    with TestClient(app) as tc:
        unauth = tc.post("/admin/reload")
        assert unauth.status_code == 401
        with_auth = tc.post("/admin/reload",
                            headers={"Authorization": "Bearer secret"})
        assert with_auth.status_code == 200
