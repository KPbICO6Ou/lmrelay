#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""KeyRing.from_env merges toml keys + env keys."""

import textwrap
from pathlib import Path

from freellama.core.keys import KeyRing, merge_keys


def write(path: Path, text: str) -> None:
    path.write_text(textwrap.dedent(text), encoding="utf-8")


def test_merge_keys_dedupes():
    assert merge_keys(["a", "b"], ["b", "c"]) == ["a", "b", "c"]


def test_merge_keys_drops_empty():
    assert merge_keys(["a", ""], ["", "b"]) == ["a", "b"]


def test_from_env_picks_up_toml_keys(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FREELLAMA_HOME", str(tmp_path / "home"))
    write(tmp_path / "freellama.toml", """
        [provider.openrouter]
        [[provider.openrouter.keys]]
        api_key = "or-toml-1"
        [[provider.openrouter.keys]]
        api_key = "or-toml-2"

        [provider.groq]
        [[provider.groq.keys]]
        api_key = "g-toml"
    """)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    ring = KeyRing.from_env(env={})
    assert ring.get("openrouter") == ["or-toml-1", "or-toml-2"]
    assert ring.get("groq") == ["g-toml"]


def test_env_keys_extend_toml_keys(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FREELLAMA_HOME", str(tmp_path / "home"))
    write(tmp_path / "freellama.toml", """
        [provider.openrouter]
        [[provider.openrouter.keys]]
        api_key = "or-toml"
    """)
    ring = KeyRing.from_env(env={"OPENROUTER_API_KEY": "or-env",
                                  "OPENROUTER_API_KEY_2": "or-env-2"})
    assert ring.get("openrouter") == ["or-toml", "or-env", "or-env-2"]


def test_cloudflare_account_id_from_toml(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FREELLAMA_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("CLOUDFLARE_ACCOUNT_ID", raising=False)
    write(tmp_path / "freellama.toml", """
        [provider.cloudflare_wai]
        account_id = "acc-1"
        [[provider.cloudflare_wai.keys]]
        api_key = "cf-key"
    """)
    KeyRing.from_env(env={})
    import os
    assert os.environ.get("CLOUDFLARE_ACCOUNT_ID") == "acc-1"
    monkeypatch.delenv("CLOUDFLARE_ACCOUNT_ID", raising=False)


def test_ollama_backend_url_from_toml(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FREELLAMA_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("OLLAMA_BACKEND_URL", raising=False)
    write(tmp_path / "freellama.toml", """
        [provider.ollama_backend]
        base_url = "http://10.0.0.7:11435"
    """)
    ring = KeyRing.from_env(env={})
    assert ring.get("ollama_backend") == [""]
    import os
    assert os.environ.get("OLLAMA_BACKEND_URL") == "http://10.0.0.7:11435"
    monkeypatch.delenv("OLLAMA_BACKEND_URL", raising=False)
