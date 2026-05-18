#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""OpenAI Codex CLI — OpenAI protocol (writes ~/.codex/config.toml)."""

import shutil
from pathlib import Path

# Local imports
from freellama.integrations.base import BaseIntegration, LaunchSpec

CONFIG_PATH = Path.home() / ".codex" / "config.toml"


class CodexIntegration(BaseIntegration):
    name = "codex"
    description = "OpenAI Codex CLI"

    def prepare_launch(self, user_argv: list[str], base_url: str) -> LaunchSpec:
        self._patch_config(base_url)
        env = {
            "OPENAI_API_BASE": f"{base_url}/v1",
            "OPENAI_BASE_URL": f"{base_url}/v1",
            "OPENAI_API_KEY":  "freellama-stub-token",
        }
        binary = shutil.which("codex") or "codex"
        return LaunchSpec(env_updates=env, argv=[binary, *user_argv])

    def bind(self, base_url: str) -> str:
        self._patch_config(base_url)
        return str(CONFIG_PATH)

    def _patch_config(self, base_url: str) -> None:
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        body = (
            "[providers.freellama]\n"
            f"base_url = \"{base_url}/v1\"\n"
            "env_key  = \"FREELLAMA_STUB\"\n"
            "name     = \"freellama\"\n"
            "\n"
            "[profiles.default]\n"
            "provider = \"freellama\"\n"
            "model    = \"openrouter/coding\"\n"
        )
        CONFIG_PATH.write_text(body, encoding="utf-8")
