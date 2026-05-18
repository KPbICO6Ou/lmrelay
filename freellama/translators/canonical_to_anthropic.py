#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render canonical chunks back into Anthropic /v1/messages stream and object."""

import json
import uuid
from collections.abc import AsyncIterator

# Local imports
from freellama.core.types import ChatResponseChunk
from freellama.translators.stream_framing import sse_event


def map_finish_reason(reason: str | None) -> str:
    """Anthropic stop_reason values: end_turn / max_tokens / stop_sequence / tool_use."""
    mapping = {
        "stop":           "end_turn",
        "length":         "max_tokens",
        "tool_calls":     "tool_use",
        "content_filter": "end_turn",
    }
    return mapping.get(reason or "stop", "end_turn")


def parse_tool_call_arguments(arguments: str | dict) -> dict:
    if isinstance(arguments, dict):
        return arguments
    if not arguments:
        return {}
    try:
        return json.loads(arguments)
    except json.JSONDecodeError:
        return {}


async def aggregate_messages_response(
    chunks: AsyncIterator[ChatResponseChunk],
    model: str,
) -> dict:
    """Non-streaming: concatenate deltas into one Anthropic message object."""
    text_buffer = ""
    tool_calls: list[dict] = []
    finish_reason: str | None = None
    usage: dict | None = None
    async for chunk in chunks:
        text_buffer += chunk.delta_text
        if chunk.delta_tool_calls:
            tool_calls.extend(chunk.delta_tool_calls)
        if chunk.finish_reason:
            finish_reason = chunk.finish_reason
        if chunk.usage:
            usage = chunk.usage

    content_blocks: list[dict] = []
    if text_buffer:
        content_blocks.append({"type": "text", "text": text_buffer})
    for tc in tool_calls:
        fn = tc.get("function") or {}
        content_blocks.append({
            "type":  "tool_use",
            "id":    tc.get("id") or ("toolu_" + uuid.uuid4().hex[:24]),
            "name":  fn.get("name", ""),
            "input": parse_tool_call_arguments(fn.get("arguments", "{}")),
        })

    response: dict = {
        "id":            "msg_" + uuid.uuid4().hex[:24],
        "type":          "message",
        "role":          "assistant",
        "model":         model,
        "content":       content_blocks,
        "stop_reason":   map_finish_reason(finish_reason),
        "stop_sequence": None,
    }
    if usage:
        response["usage"] = {
            "input_tokens":  usage.get("prompt_tokens", 0),
            "output_tokens": usage.get("completion_tokens", 0),
        }
    return response


async def format_messages_stream(
    chunks: AsyncIterator[ChatResponseChunk],
    model: str,
) -> AsyncIterator[bytes]:
    """Canonical -> Anthropic SSE message_start / content_block_* / message_delta / message_stop."""
    message_id = "msg_" + uuid.uuid4().hex[:24]

    yield sse_event("message_start", {
        "type": "message_start",
        "message": {
            "id":            message_id,
            "type":          "message",
            "role":          "assistant",
            "content":       [],
            "model":         model,
            "stop_reason":   None,
            "stop_sequence": None,
            "usage":         {"input_tokens": 0, "output_tokens": 0},
        },
    })

    text_block_open = False
    tool_blocks_emitted = 0
    finish_reason: str | None = None
    usage: dict | None = None

    async for chunk in chunks:
        if chunk.delta_text:
            if not text_block_open:
                text_block_open = True
                yield sse_event("content_block_start", {
                    "type":  "content_block_start",
                    "index": 0,
                    "content_block": {"type": "text", "text": ""},
                })
            yield sse_event("content_block_delta", {
                "type":  "content_block_delta",
                "index": 0,
                "delta": {"type": "text_delta", "text": chunk.delta_text},
            })
        for tc in chunk.delta_tool_calls or []:
            block_index = (1 if text_block_open else 0) + tool_blocks_emitted
            fn = tc.get("function") or {}
            tool_blocks_emitted += 1
            yield sse_event("content_block_start", {
                "type":  "content_block_start",
                "index": block_index,
                "content_block": {
                    "type":  "tool_use",
                    "id":    tc.get("id") or ("toolu_" + uuid.uuid4().hex[:24]),
                    "name":  fn.get("name", ""),
                    "input": {},
                },
            })
            yield sse_event("content_block_delta", {
                "type":  "content_block_delta",
                "index": block_index,
                "delta": {
                    "type":         "input_json_delta",
                    "partial_json": fn.get("arguments", "") if isinstance(fn.get("arguments"), str) else json.dumps(fn.get("arguments") or {}),
                },
            })
            yield sse_event("content_block_stop", {
                "type": "content_block_stop", "index": block_index,
            })
        if chunk.finish_reason:
            finish_reason = chunk.finish_reason
        if chunk.usage:
            usage = chunk.usage

    if text_block_open:
        yield sse_event("content_block_stop", {"type": "content_block_stop", "index": 0})

    yield sse_event("message_delta", {
        "type":  "message_delta",
        "delta": {
            "stop_reason":   map_finish_reason(finish_reason),
            "stop_sequence": None,
        },
        "usage": {
            "output_tokens": (usage or {}).get("completion_tokens", 0),
        },
    })
    yield sse_event("message_stop", {"type": "message_stop"})
