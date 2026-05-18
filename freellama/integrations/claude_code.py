#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Claude Code CLI — Anthropic protocol via /anthropic prefix."""

import json
import shutil
from pathlib import Path

# Local imports
from freellama.integrations.base import BaseIntegration, LaunchSpec


class ClaudeCodeIntegration(BaseIntegration):
    name = "claude"
    description = "Anthropic's Claude Code CLI"

    def prepare_launch(self, user_argv: list[str], base_url: str) -> LaunchSpec:
        env = {
            "ANTHROPIC_BASE_URL":  f"{base_url}/anthropic",
            "ANTHROPIC_API_KEY":   "freellama-stub-token",
            "DISABLE_TELEMETRY":   "1",
            "DISABLE_AUTOUPDATER": "1",
        }
        binary = shutil.which("claude") or "claude"
        return LaunchSpec(env_updates=env, argv=[binary, *user_argv])

    def bind(self, base_url: str) -> str:
        path = Path.home() / ".claude" / "settings.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        config: dict = {}
        if path.exists():
            try:
                config = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                config = {}
        env = config.setdefault("env", {})
        env["ANTHROPIC_BASE_URL"] = f"{base_url}/anthropic"
        env["ANTHROPIC_API_KEY"]  = "freellama-stub-token"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(config, indent=2), encoding="utf-8")
        tmp.replace(path)
        return str(path)
