#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render canonical chat chunks back into Ollama NDJSON wire format."""

import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime

# Local imports
from freellama.core.types import ChatResponseChunk
from freellama.translators.stream_framing import ndjson_chunk


def now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def chunk_to_ollama_payload(chunk: ChatResponseChunk, model: str) -> dict:
    payload: dict = {
        "model":      model,
        "created_at": now_iso(),
        "message": {
            "role":    "assistant",
            "content": chunk.delta_text,
        },
        "done": chunk.finish_reason is not None,
    }
    if chunk.delta_tool_calls:
        payload["message"]["tool_calls"] = chunk.delta_tool_calls
    if chunk.finish_reason:
        payload["done_reason"] = chunk.finish_reason
        if chunk.usage:
            payload["prompt_eval_count"] = chunk.usage.get("prompt_tokens", 0)
            payload["eval_count"]        = chunk.usage.get("completion_tokens", 0)
    return payload


async def format_chat_stream(
    chunks: AsyncIterator[ChatResponseChunk],
    model: str,
) -> AsyncIterator[bytes]:
    """Canonical chunks -> Ollama NDJSON stream bytes."""
    async for chunk in chunks:
        payload = chunk_to_ollama_payload(chunk, model)
        yield ndjson_chunk(payload)


async def aggregate_chat_response(
    chunks: AsyncIterator[ChatResponseChunk],
    model: str,
) -> dict:
    """Non-streaming: concatenate deltas, return one Ollama response object."""
    accumulated_text = ""
    tool_calls: list[dict] = []
    finish_reason: str | None = None
    usage: dict | None = None
    async for chunk in chunks:
        accumulated_text += chunk.delta_text
        if chunk.delta_tool_calls:
            tool_calls.extend(chunk.delta_tool_calls)
        if chunk.finish_reason:
            finish_reason = chunk.finish_reason
        if chunk.usage:
            usage = chunk.usage
    message: dict = {"role": "assistant", "content": accumulated_text}
    if tool_calls:
        message["tool_calls"] = tool_calls
    response: dict = {
        "model":      model,
        "created_at": now_iso(),
        "message":    message,
        "done":       True,
        "done_reason": finish_reason or "stop",
    }
    if usage:
        response["prompt_eval_count"] = usage.get("prompt_tokens", 0)
        response["eval_count"]        = usage.get("completion_tokens", 0)
    return response


async def format_generate_stream(
    chunks: AsyncIterator[ChatResponseChunk],
    model: str,
) -> AsyncIterator[bytes]:
    """Canonical -> Ollama /api/generate NDJSON (uses 'response' field, not 'message')."""
    async for chunk in chunks:
        payload: dict = {
            "model":      model,
            "created_at": now_iso(),
            "response":   chunk.delta_text,
            "done":       chunk.finish_reason is not None,
        }
        if chunk.finish_reason:
            payload["done_reason"] = chunk.finish_reason
            if chunk.usage:
                payload["prompt_eval_count"] = chunk.usage.get("prompt_tokens", 0)
                payload["eval_count"]        = chunk.usage.get("completion_tokens", 0)
        yield (json.dumps(payload) + "\n").encode("utf-8")


async def aggregate_generate_response(
    chunks: AsyncIterator[ChatResponseChunk],
    model: str,
) -> dict:
    text = ""
    finish_reason: str | None = None
    usage: dict | None = None
    async for chunk in chunks:
        text += chunk.delta_text
        if chunk.finish_reason:
            finish_reason = chunk.finish_reason
        if chunk.usage:
            usage = chunk.usage
    response: dict = {
        "model":       model,
        "created_at":  now_iso(),
        "response":    text,
        "done":        True,
        "done_reason": finish_reason or "stop",
    }
    if usage:
        response["prompt_eval_count"] = usage.get("prompt_tokens", 0)
        response["eval_count"]        = usage.get("completion_tokens", 0)
    return response
