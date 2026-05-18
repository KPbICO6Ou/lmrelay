#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Google Gemini CLI — best-effort, treats OpenAI endpoint as gateway."""

import json
import shutil
from pathlib import Path

# Local imports
from freellama.integrations.base import BaseIntegration, LaunchSpec

CONFIG_PATH = Path.home() / ".gemini" / "settings.json"


class GeminiIntegration(BaseIntegration):
    name = "gemini"
    description = "Google Gemini CLI (best-effort, OpenAI-compat shim)"

    def prepare_launch(self, user_argv: list[str], base_url: str) -> LaunchSpec:
        env = {
            "GEMINI_API_KEY":    "freellama-stub-token",
            "GOOGLE_API_KEY":    "freellama-stub-token",
            "GEMINI_API_BASE":   f"{base_url}/v1",
            "OPENAI_API_BASE":   f"{base_url}/v1",
            "OPENAI_API_KEY":    "freellama-stub-token",
        }
        binary = shutil.which("gemini") or "gemini"
        return LaunchSpec(env_updates=env, argv=[binary, *user_argv])

    def bind(self, base_url: str) -> str:
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        config: dict = {}
        if CONFIG_PATH.exists():
            try:
                config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                config = {}
        config["apiEndpoint"] = f"{base_url}/v1"
        config["apiKey"] = "freellama-stub-token"
        tmp = CONFIG_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(config, indent=2), encoding="utf-8")
        tmp.replace(CONFIG_PATH)
        return str(CONFIG_PATH)
