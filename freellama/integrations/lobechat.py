#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""LobeChat — emits a docker-compose snippet pointing at freellama."""

from pathlib import Path

# Local imports
from freellama.integrations.base import BaseIntegration, LaunchSpec

SNIPPET_PATH = Path.cwd() / "lobechat-freellama.docker-compose.yml"


class LobeChatIntegration(BaseIntegration):
    name = "lobechat"
    description = "LobeChat WebUI (docker)"

    def prepare_launch(self, user_argv: list[str], base_url: str) -> LaunchSpec:
        return LaunchSpec(env_updates={}, argv=[])

    def bind(self, base_url: str) -> str:
        body = (
            "services:\n"
            "  lobechat:\n"
            "    image: lobehub/lobe-chat:latest\n"
            "    container_name: lobechat\n"
            "    restart: unless-stopped\n"
            "    ports:\n"
            "      - \"3210:3210\"\n"
            "    environment:\n"
            f"      OPENAI_PROXY_URL: \"{base_url}/v1\"\n"
            "      OPENAI_API_KEY:   \"freellama-stub-token\"\n"
            "      OPENAI_MODEL_LIST: \"+openrouter/coding,+free,+fast,+quality\"\n"
        )
        SNIPPET_PATH.write_text(body, encoding="utf-8")
        return str(SNIPPET_PATH)
