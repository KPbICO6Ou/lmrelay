#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Translate Ollama /api/{chat,generate,embed} bodies to canonical."""

from typing import Any

# Local imports
from freellama.core.types import ChatMessage, ChatRequest, EmbeddingRequest, ToolDef


def translate_format(fmt: Any) -> dict | None:
    if fmt is None:
        return None
    if fmt == "json":
        return {"type": "json_object"}
    if isinstance(fmt, dict):
        return {"type": "json_schema", "json_schema": {"schema": fmt}}
    return None


def translate_message(message: dict) -> ChatMessage:
    return ChatMessage(
        role=message.get("role", "user"),
        content=message.get("content", ""),
        tool_calls=message.get("tool_calls"),
        tool_call_id=message.get("tool_call_id"),
    )


def translate_chat_request(body: dict[str, Any]) -> ChatRequest:
    """Ollama /api/chat body -> canonical ChatRequest."""
    options = body.get("options") or {}
    tools_raw = body.get("tools") or []
    return ChatRequest(
        model=body["model"],
        messages=[translate_message(m) for m in body.get("messages", [])],
        tools=[ToolDef(**t) for t in tools_raw] or None,
        stream=bool(body.get("stream", True)),
        temperature=options.get("temperature"),
        top_p=options.get("top_p"),
        max_tokens=options.get("num_predict"),
        stop=options.get("stop"),
        seed=options.get("seed"),
        response_format=translate_format(body.get("format")),
    )


def translate_generate_request(body: dict[str, Any]) -> ChatRequest:
    """Ollama /api/generate body -> canonical ChatRequest (single user turn)."""
    options = body.get("options") or {}
    messages: list[ChatMessage] = []
    system = body.get("system")
    if system:
        messages.append(ChatMessage(role="system", content=system))
    prompt = body.get("prompt", "")
    if prompt:
        messages.append(ChatMessage(role="user", content=prompt))
    return ChatRequest(
        model=body["model"],
        messages=messages,
        stream=bool(body.get("stream", True)),
        temperature=options.get("temperature"),
        top_p=options.get("top_p"),
        max_tokens=options.get("num_predict"),
        stop=options.get("stop"),
        seed=options.get("seed"),
        response_format=translate_format(body.get("format")),
    )


def translate_embed_request(body: dict[str, Any]) -> EmbeddingRequest:
    """Ollama /api/embed body -> canonical EmbeddingRequest.

    Ollama uses 'input' (new) or 'prompt' (legacy /api/embeddings).
    """
    raw = body.get("input")
    if raw is None:
        raw = body.get("prompt", "")
    return EmbeddingRequest(model=body["model"], input=raw)
