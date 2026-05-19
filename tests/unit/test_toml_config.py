#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""lmrelay.toml parsing + config build precedence."""

import textwrap
from pathlib import Path

from lmrelay.core.toml_config import (
    extract_provider_field,
    extract_provider_keys,
    load_toml_data,
)


def write(path: Path, text: str) -> None:
    path.write_text(textwrap.dedent(text), encoding="utf-8")


def test_load_toml_missing_returns_empty(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("LMRELAY_HOME", str(tmp_path / "no-home"))
    assert load_toml_data() == {}


def test_extract_provider_keys_multi(tmp_path):
    p = tmp_path / "lmrelay.toml"
    write(p, """
        [provider.openrouter]
        [[provider.openrouter.keys]]
        api_key = "k1"
        label   = "primary"

        [[provider.openrouter.keys]]
        api_key = "k2"
    """)
    data = load_toml_data(p)
    keys = extract_provider_keys(data, "openrouter")
    assert keys == ["k1", "k2"]


def test_extract_provider_keys_empty_section(tmp_path):
    p = tmp_path / "lmrelay.toml"
    write(p, """
        [server]
        port = 11434
    """)
    data = load_toml_data(p)
    assert extract_provider_keys(data, "openrouter") == []


def test_extract_provider_field(tmp_path):
    p = tmp_path / "lmrelay.toml"
    write(p, """
        [provider.cloudflare_wai]
        account_id = "abc-1"

        [provider.ollama_backend]
        base_url = "http://192.168.1.5:11435"
    """)
    data = load_toml_data(p)
    assert extract_provider_field(data, "cloudflare_wai", "account_id") == "abc-1"
    assert extract_provider_field(data, "ollama_backend", "base_url") == "http://192.168.1.5:11435"
    assert extract_provider_field(data, "openrouter", "account_id") is None


def test_load_config_reads_toml(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("LMRELAY_HOME", str(tmp_path / "home"))
    for var in ("LMRELAY_HOST", "LMRELAY_PORT", "LMRELAY_LOG_LEVEL",
                "LMRELAY_TOKEN", "LMRELAY_DISABLED_PROVIDERS",
                "LMRELAY_METRICS"):
        monkeypatch.delenv(var, raising=False)
    write(tmp_path / "lmrelay.toml", """
        [server]
        host       = "127.0.0.1"
        port       = 9090
        log_level  = "DEBUG"
        auth_token = "tok-from-toml"

        [runtime]
        cooldown_seconds   = 90
        disabled_providers = ["groq", "huggingface"]

        [metrics]
        enabled = true
    """)
    from lmrelay.config import load_config
    config = load_config()
    assert config.host == "127.0.0.1"
    assert config.port == 9090
    assert config.log_level == "DEBUG"
    assert config.auth_token == "tok-from-toml"
    assert config.cooldown_seconds == 90
    assert config.metrics_enabled is True
    assert "groq" in config.disabled_providers
    assert "huggingface" in config.disabled_providers
    assert config.toml_path == (tmp_path / "lmrelay.toml").resolve() or \
           config.toml_path == tmp_path / "lmrelay.toml"


def test_env_overrides_toml(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("LMRELAY_HOME", str(tmp_path / "home"))
    write(tmp_path / "lmrelay.toml", """
        [server]
        port = 9090
    """)
    monkeypatch.setenv("LMRELAY_PORT", "12345")
    from lmrelay.config import load_config
    config = load_config()
    assert config.port == 12345
