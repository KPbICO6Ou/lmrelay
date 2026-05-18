#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Continue.dev — OpenAI protocol via ~/.continue/config.yaml."""

from pathlib import Path

# Local imports
from freellama.integrations.base import BaseIntegration, LaunchSpec

CONFIG_PATH = Path.home() / ".continue" / "config.yaml"


class ContinueIntegration(BaseIntegration):
    name = "continue"
    description = "Continue (IDE extension)"

    def prepare_launch(self, user_argv: list[str], base_url: str) -> LaunchSpec:
        return LaunchSpec(
            env_updates={
                "OPENAI_API_BASE": f"{base_url}/v1",
                "OPENAI_API_KEY":  "freellama-stub-token",
            },
            argv=[],
        )

    def bind(self, base_url: str) -> str:
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        body = (
            "name: freellama-config\n"
            "version: 0.0.1\n"
            "models:\n"
            "  - title:    freellama-coding\n"
            "    provider: openai\n"
            f"    apiBase:  {base_url}/v1\n"
            "    apiKey:   freellama-stub-token\n"
            "    model:    openrouter/coding\n"
            "  - title:    freellama-fast\n"
            "    provider: openai\n"
            f"    apiBase:  {base_url}/v1\n"
            "    apiKey:   freellama-stub-token\n"
            "    model:    fast\n"
        )
        CONFIG_PATH.write_text(body, encoding="utf-8")
        return str(CONFIG_PATH)
