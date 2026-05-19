#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Integration registry — single source for `lmrelay run/bind` lookups."""

# Local imports
from lmrelay.integrations.aider import AiderIntegration
from lmrelay.integrations.base import BaseIntegration
from lmrelay.integrations.claude_code import ClaudeCodeIntegration
from lmrelay.integrations.codex import CodexIntegration
from lmrelay.integrations.continue_ import ContinueIntegration
from lmrelay.integrations.cursor import CursorIntegration
from lmrelay.integrations.gemini import GeminiIntegration
from lmrelay.integrations.lobechat import LobeChatIntegration
from lmrelay.integrations.openclaw import OpenClawIntegration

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
