#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Integration registry — single source for `freellama run/bind` lookups."""

# Local imports
from freellama.integrations.aider import AiderIntegration
from freellama.integrations.base import BaseIntegration
from freellama.integrations.claude_code import ClaudeCodeIntegration
from freellama.integrations.codex import CodexIntegration
from freellama.integrations.continue_ import ContinueIntegration
from freellama.integrations.cursor import CursorIntegration
from freellama.integrations.gemini import GeminiIntegration
from freellama.integrations.lobechat import LobeChatIntegration
from freellama.integrations.openclaw import OpenClawIntegration

INTEGRATIONS: dict[str, BaseIntegration] = {
    "claude":   ClaudeCodeIntegration(),
    "openclaw": OpenClawIntegration(),
    "codex":    CodexIntegration(),
    "gemini":   GeminiIntegration(),
    "aider":    AiderIntegration(),
    "continue": ContinueIntegration(),
    "cursor":   CursorIntegration(),
    "lobechat": LobeChatIntegration(),
}
