#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""OpenClaw coding agent — OpenAI protocol."""

import json
import shutil
from pathlib import Path

# Local imports
from freellama.integrations.base import BaseIntegration, LaunchSpec

CONFIG_PATH = Path.home() / ".openclaw" / "openclaw.json"


class OpenClawIntegration(BaseIntegration):
    name = "openclaw"
    description = "OpenClaw coding agent"

    def prepare_launch(self, user_argv: list[str], base_url: str) -> LaunchSpec:
        self._patch_config(base_url)
        env = {
            "OPENAI_API_BASE":    f"{base_url}/v1",
            "OPENAI_API_KEY":     "freellama-stub-token",
            "OPENROUTER_API_KEY": "freellama-stub-token",
        }
        binary = shutil.which("openclaw") or "openclaw"
        return LaunchSpec(env_updates=env, argv=[binary, *user_argv])

    def bind(self, base_url: str) -> str:
        self._patch_config(base_url)
        return str(CONFIG_PATH)

    def _patch_config(self, base_url: str) -> None:
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        config: dict = {}
        if CONFIG_PATH.exists():
            try:
                config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                config = {}
        agents = config.setdefault("agents", {})
        defaults = agents.setdefault("defaults", {})
        model = defaults.setdefault("model", {})
        model["primary"] = "openrouter/coding"
        model["fallbacks"] = ["openrouter/free", "openrouter/fast", "openrouter/quality"]
        defaults.setdefault("models", {})
        for m in ("openrouter/coding", "openrouter/free", "openrouter/fast", "openrouter/quality"):
            defaults["models"].setdefault(
                m,
                {"baseUrl": f"{base_url}/v1", "apiKey": "freellama-stub-token"},
            )
        tmp = CONFIG_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(config, indent=2), encoding="utf-8")
        tmp.replace(CONFIG_PATH)
