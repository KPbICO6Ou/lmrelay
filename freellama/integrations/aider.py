#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Aider — OpenAI protocol via ~/.aider.conf.yml."""

import shutil
from pathlib import Path

# Local imports
from freellama.integrations.base import BaseIntegration, LaunchSpec

CONFIG_PATH = Path.home() / ".aider.conf.yml"


class AiderIntegration(BaseIntegration):
    name = "aider"
    description = "Aider coding agent"

    def prepare_launch(self, user_argv: list[str], base_url: str) -> LaunchSpec:
        env = {
            "OPENAI_API_BASE": f"{base_url}/v1",
            "OPENAI_API_KEY":  "freellama-stub-token",
        }
        binary = shutil.which("aider") or "aider"
        return LaunchSpec(env_updates=env, argv=[binary, *user_argv])

    def bind(self, base_url: str) -> str:
        body = (
            f"openai-api-base: {base_url}/v1\n"
            "openai-api-key:  freellama-stub-token\n"
            "model:           openai/openrouter/coding\n"
        )
        CONFIG_PATH.write_text(body, encoding="utf-8")
        return str(CONFIG_PATH)
