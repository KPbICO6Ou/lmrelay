#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Anthropic translator: system top-level, tool_use blocks, streaming events."""


import pytest

from freellama.core.types import ChatResponseChunk
from freellama.translators.anthropic_to_canonical import (
    translate_chat_request,
    translate_content_blocks,
)
from freellama.translators.canonical_to_anthropic import (
    aggregate_messages_response,
    format_messages_stream,
    map_finish_reason,
)


def test_system_top_level_becomes_system_message():
    body = {
        "model":    "claude-opus",
        "system":   "You are concise.",
        "messages": [{"role": "user", "content": "hi"}],
    }
    request = translate_chat_request(body)
    assert request.messages[0].role == "system"
    assert "concise" in request.messages[0].content


def test_tool_use_block_becomes_tool_calls():
    body = {
        "model":    "claude-opus",
        "messages": [{
            "role": "assistant",
            "content": [
                {"type": "text", "text": "let me help"},
                {"type": "tool_use", "id": "tx", "name": "get_weather",
                 "input": {"city": "Paris"}},
            ],
        }],
    }
    request = translate_chat_request(body)
    assistant = request.messages[0]
    assert assistant.tool_calls
    fn = assistant.tool_calls[0]["function"]
    assert fn["name"] == "get_weather"
    assert "Paris" in fn["arguments"]


def test_tool_result_becomes_tool_message():
    text, _calls, result_for = translate_content_blocks([
        {"type": "tool_result", "tool_use_id": "tx", "content": "23C"},
    ])
    assert text == "23C"
    assert result_for == "tx"


def test_anthropic_tools_translate_to_function_defs():
    body = {
        "model":    "claude",
        "messages": [{"role": "user", "content": "x"}],
        "tools": [{
            "name":        "get_weather",
            "description": "fetch the weather",
            "input_schema": {"type": "object", "properties": {"city": {"type": "string"}}},
        }],
    }
    request = translate_chat_request(body)
    assert request.tools
    fn = request.tools[0].function
    assert fn["name"] == "get_weather"
    assert fn["parameters"]["properties"]["city"]["type"] == "string"


def test_map_finish_reason():
    assert map_finish_reason("stop") == "end_turn"
    assert map_finish_reason("length") == "max_tokens"
    assert map_finish_reason("tool_calls") == "tool_use"
    assert map_finish_reason(None) == "end_turn"


async def _aiter(items):
    for i in items:
        yield i


@pytest.mark.asyncio
async def test_aggregate_messages_response_shape():
    chunks = [
        ChatResponseChunk(delta_text="he"),
        ChatResponseChunk(delta_text="llo", finish_reason="stop",
                          usage={"prompt_tokens": 3, "completion_tokens": 5}),
    ]
    result = await aggregate_messages_response(_aiter(chunks), model="claude")
    assert result["type"] == "message"
    assert result["content"][0]["type"] == "text"
    assert result["content"][0]["text"] == "hello"
    assert result["stop_reason"] == "end_turn"
    assert result["usage"]["output_tokens"] == 5


@pytest.mark.asyncio
async def test_messages_stream_event_order():
    chunks = [
        ChatResponseChunk(delta_text="hello", finish_reason="stop"),
    ]
    out = b""
    async for line in format_messages_stream(_aiter(chunks), model="claude"):
        out += line
    text = out.decode("utf-8")
    order = [
        text.index("event: message_start"),
        text.index("event: content_block_start"),
        text.index("event: content_block_delta"),
        text.index("event: content_block_stop"),
        text.index("event: message_delta"),
        text.index("event: message_stop"),
    ]
    assert order == sorted(order)
