#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render canonical chunks back into OpenAI chat-completion SSE / object."""

import time
import uuid
from collections.abc import AsyncIterator
from typing import Any

# Local imports
from freellama.core.types import ChatMessage, ChatRequest, ChatResponseChunk
from freellama.translators.stream_framing import sse_done, sse_event


def serialize_message(message: ChatMessage) -> dict:
    out: dict[str, Any] = {"role": message.role, "content": message.content}
    if message.name:
        out["name"] = message.name
    if message.tool_calls:
        out["tool_calls"] = message.tool_calls
    if message.tool_call_id:
        out["tool_call_id"] = message.tool_call_id
    return out


def serialize_chat_request(request: ChatRequest, override_model: str | None = None) -> dict:
    """Canonical -> OpenAI /v1/chat/completions request body (used by providers)."""
    body: dict[str, Any] = {
        "model": override_model or request.model,
        "messages": [serialize_message(m) for m in request.messages],
        "stream":   request.stream,
    }
    if request.tools:
        body["tools"] = [
            {"type": t.type, "function": t.function} for t in request.tools
        ]
    if request.tool_choice is not None:
        body["tool_choice"] = request.tool_choice
    if request.temperature is not None:
        body["temperature"] = request.temperature
    if request.top_p is not None:
        body["top_p"] = request.top_p
    if request.max_tokens is not None:
        body["max_tokens"] = request.max_tokens
    if request.stop:
        body["stop"] = request.stop
    if request.seed is not None:
        body["seed"] = request.seed
    if request.response_format is not None:
        body["response_format"] = request.response_format
    return body


def parse_chat_stream_chunk(chunk_data: dict, model: str) -> ChatResponseChunk:
    """OpenAI SSE chunk dict -> canonical ChatResponseChunk."""
    choices = chunk_data.get("choices") or [{}]
    choice = choices[0]
    delta = choice.get("delta") or {}
    delta_text = delta.get("content") or ""
    if delta_text is None:
        delta_text = ""
    tool_calls = delta.get("tool_calls") or []
    finish_reason = choice.get("finish_reason")
    usage = chunk_data.get("usage")
    return ChatResponseChunk(
        request_id=chunk_data.get("id", ""),
        model=model,
        delta_text=delta_text,
        delta_tool_calls=tool_calls,
        finish_reason=finish_reason if finish_reason in ("stop", "length", "tool_calls", "content_filter") else None,
        usage=usage,
    )


def parse_chat_response(response_data: dict, model: str) -> ChatResponseChunk:
    """OpenAI non-streaming response -> single canonical chunk with finish_reason."""
    choices = response_data.get("choices") or [{}]
    choice = choices[0]
    message = choice.get("message") or {}
    content = message.get("content") or ""
    if not isinstance(content, str):
        content = str(content)
    tool_calls = message.get("tool_calls") or []
    raw_finish = choice.get("finish_reason") or "stop"
    finish: str = raw_finish if raw_finish in ("stop", "length", "tool_calls", "content_filter") else "stop"
    return ChatResponseChunk(
        request_id=response_data.get("id", ""),
        model=model,
        delta_text=content,
        delta_tool_calls=tool_calls,
        finish_reason=finish,  # type: ignore[arg-type]
        usage=response_data.get("usage"),
    )


def chunk_to_openai_sse_payload(
    chunk: ChatResponseChunk,
    request_id: str,
    model: str,
    created: int,
) -> dict:
    delta: dict = {}
    if chunk.delta_text:
        delta["content"] = chunk.delta_text
    if chunk.delta_tool_calls:
        delta["tool_calls"] = chunk.delta_tool_calls
    if not chunk.delta_text and not chunk.delta_tool_calls:
        delta["content"] = ""
    return {
        "id":      request_id,
        "object":  "chat.completion.chunk",
        "created": created,
        "model":   model,
        "choices": [{
            "index":         0,
            "delta":         delta,
            "finish_reason": chunk.finish_reason,
        }],
    }


async def format_chat_stream(
    chunks: AsyncIterator[ChatResponseChunk],
    model: str,
) -> AsyncIterator[bytes]:
    """Canonical chunks -> OpenAI SSE stream."""
    request_id = "chatcmpl-" + uuid.uuid4().hex[:24]
    created = int(time.time())
    first_emitted = False
    async for chunk in chunks:
        if not first_emitted:
            first_emitted = True
            yield sse_event(None, {
                "id":      request_id,
                "object":  "chat.completion.chunk",
                "created": created,
                "model":   model,
                "choices": [{"index": 0, "delta": {"role": "assistant"}, "finish_reason": None}],
            })
        yield sse_event(None, chunk_to_openai_sse_payload(chunk, request_id, model, created))
    yield sse_done()


async def aggregate_chat_response(
    chunks: AsyncIterator[ChatResponseChunk],
    model: str,
) -> dict:
    request_id = "chatcmpl-" + uuid.uuid4().hex[:24]
    created = int(time.time())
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
        "id":      request_id,
        "object":  "chat.completion",
        "created": created,
        "model":   model,
        "choices": [{
            "index":         0,
            "message":       message,
            "finish_reason": finish_reason or "stop",
        }],
    }
    if usage:
        response["usage"] = usage
    return response
