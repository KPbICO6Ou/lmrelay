#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Streaming envelope helpers: NDJSON (Ollama) and SSE (OpenAI/Anthropic)."""

import json
from typing import Any


def ndjson_chunk(payload: dict) -> bytes:
    """Single NDJSON record: compact JSON + newline."""
    return (json.dumps(payload, separators=(",", ":")) + "\n").encode("utf-8")


def sse_event(event: str | None, data: dict | str) -> bytes:
    """OpenAI-style SSE: 'data: <json>\\n\\n' or 'event: X\\ndata: Y\\n\\n'."""
    body = json.dumps(data) if isinstance(data, dict) else data
    if event:
        return f"event: {event}\ndata: {body}\n\n".encode()
    return f"data: {body}\n\n".encode()


def sse_done() -> bytes:
    """OpenAI's terminator."""
    return b"data: [DONE]\n\n"


def parse_sse_data_line(line: str) -> dict[str, Any] | None:
    """Decode one 'data: ...' line; return None for [DONE] / blank / comment."""
    if not line.startswith("data:"):
        return None
    payload = line[len("data:"):].strip()
    if not payload or payload == "[DONE]":
        return None
    try:
        return json.loads(payload)
    except json.JSONDecodeError:
        return None
