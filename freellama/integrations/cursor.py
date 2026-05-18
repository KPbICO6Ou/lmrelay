#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Cursor — OpenAI protocol via env / workspace settings hint."""

# Local imports
from freellama.integrations.base import BaseIntegration, LaunchSpec


class CursorIntegration(BaseIntegration):
    name = "cursor"
    description = "Cursor IDE"

    def prepare_launch(self, user_argv: list[str], base_url: str) -> LaunchSpec:
        return LaunchSpec(
            env_updates={
                "OPENAI_API_BASE": f"{base_url}/v1",
                "OPENAI_API_KEY":  "freellama-stub-token",
            },
            argv=[],
        )

    def bind(self, base_url: str) -> str:
        message = (
            "Cursor does not read a CLI config file; configure manually:\n"
            "  1. Settings → Models → OpenAI API → Override Base URL\n"
            f"     Set:  {base_url}/v1\n"
            "  2. Provide any non-empty API key (e.g., 'freellama-stub-token').\n"
            f"  3. Use 'openrouter/coding' or any model from `freellama list`.\n"
        )
        print(message)
        return "<manual: Cursor settings UI>"
