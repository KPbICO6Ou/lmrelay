#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""OpenAI translator round-trip."""


import pytest

from freellama.core.types import ChatRequest, ChatResponseChunk
from freellama.translators.canonical_to_openai import (
    aggregate_chat_response,
    format_chat_stream,
    parse_chat_response,
    parse_chat_stream_chunk,
    serialize_chat_request,
)
from freellama.translators.openai_to_canonical import (
    normalize_stop,
    translate_chat_request,
    translate_completion_request,
    translate_embeddings_request,
)


def test_translate_chat_request_tools_preserved():
    body = {
        "model": "gpt-4o-mini",
        "messages": [{"role": "user", "content": "hi"}],
        "stream":   True,
        "tools": [{
            "type": "function",
            "function": {"name": "get_weather", "parameters": {"type": "object"}},
        }],
    }
    request = translate_chat_request(body)
    assert request.stream is True
    assert request.tools and request.tools[0].function["name"] == "get_weather"


def test_normalize_stop():
    assert normalize_stop(None) is None
    assert normalize_stop("xx") == ["xx"]
    assert normalize_stop(["a", "b"]) == ["a", "b"]


def test_translate_completion_to_chat_user_turn():
    body = {"model": "x", "prompt": "Hello", "stream": False}
    request = translate_completion_request(body)
    assert request.messages[0].role == "user"
    assert request.messages[0].content == "Hello"


def test_translate_embeddings():
    body = {"model": "bge", "input": ["a", "b"]}
    request = translate_embeddings_request(body)
    assert request.input == ["a", "b"]


def test_serialize_chat_request_includes_extras():
    from freellama.core.types import ChatMessage
    request = ChatRequest(
        model="x",
        messages=[ChatMessage(role="user", content="hi")],
        stream=True,
        temperature=0.2,
        max_tokens=10,
        stop=["END"],
        seed=42,
    )
    body = serialize_chat_request(request)
    assert body["temperature"] == 0.2
    assert body["stop"] == ["END"]
    assert body["seed"] == 42


def test_parse_chat_stream_chunk():
    raw = {
        "id":      "abc",
        "choices": [{"delta": {"content": "hi"}, "finish_reason": None}],
    }
    chunk = parse_chat_stream_chunk(raw, model="m")
    assert chunk.delta_text == "hi"
    assert chunk.finish_reason is None


def test_parse_chat_response_non_streaming():
    raw = {
        "id": "abc",
        "choices": [{"message": {"role": "assistant", "content": "done"},
                     "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
    }
    chunk = parse_chat_response(raw, model="m")
    assert chunk.delta_text == "done"
    assert chunk.finish_reason == "stop"
    assert chunk.usage["total_tokens"] == 2


async def _aiter(items):
    for i in items:
        yield i


@pytest.mark.asyncio
async def test_format_chat_stream_terminates_with_done():
    chunks = [
        ChatResponseChunk(delta_text="he"),
        ChatResponseChunk(delta_text="llo", finish_reason="stop"),
    ]
    blob = b""
    async for line in format_chat_stream(_aiter(chunks), model="m"):
        blob += line
    text = blob.decode("utf-8")
    assert text.endswith("data: [DONE]\n\n")
    assert "he" in text and "llo" in text


@pytest.mark.asyncio
async def test_aggregate_chat_response_returns_completion():
    chunks = [
        ChatResponseChunk(delta_text="he"),
        ChatResponseChunk(delta_text="llo", finish_reason="stop"),
    ]
    result = await aggregate_chat_response(_aiter(chunks), model="m")
    assert result["object"] == "chat.completion"
    assert result["choices"][0]["message"]["content"] == "hello"
    assert result["choices"][0]["finish_reason"] == "stop"
