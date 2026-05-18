#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Translate OpenAI /v1/{chat/completions,completions,embeddings} bodies to canonical."""

from typing import Any

# Local imports
from freellama.core.types import ChatMessage, ChatRequest, EmbeddingRequest, ToolDef


def translate_message(message: dict) -> ChatMessage:
    return ChatMessage(
        role=message.get("role", "user"),
        content=message.get("content", ""),
        name=message.get("name"),
        tool_calls=message.get("tool_calls"),
        tool_call_id=message.get("tool_call_id"),
    )


def translate_chat_request(body: dict[str, Any]) -> ChatRequest:
    tools_raw = body.get("tools") or []
    return ChatRequest(
        model=body["model"],
        messages=[translate_message(m) for m in body.get("messages", [])],
        tools=[ToolDef(**t) for t in tools_raw] or None,
        tool_choice=body.get("tool_choice"),
        stream=bool(body.get("stream", False)),
        temperature=body.get("temperature"),
        top_p=body.get("top_p"),
        max_tokens=body.get("max_tokens") or body.get("max_completion_tokens"),
        stop=normalize_stop(body.get("stop")),
        seed=body.get("seed"),
        response_format=body.get("response_format"),
    )


def translate_completion_request(body: dict[str, Any]) -> ChatRequest:
    """Legacy /v1/completions -> canonical (treated as single-turn chat)."""
    return ChatRequest(
        model=body["model"],
        messages=[ChatMessage(role="user", content=body.get("prompt", ""))],
        stream=bool(body.get("stream", False)),
        temperature=body.get("temperature"),
        top_p=body.get("top_p"),
        max_tokens=body.get("max_tokens"),
        stop=normalize_stop(body.get("stop")),
        seed=body.get("seed"),
    )


def translate_embeddings_request(body: dict[str, Any]) -> EmbeddingRequest:
    return EmbeddingRequest(model=body["model"], input=body["input"])


def normalize_stop(stop: Any) -> list[str] | None:
    if stop is None:
        return None
    if isinstance(stop, str):
        return [stop]
    if isinstance(stop, list):
        return [str(s) for s in stop]
    return None
