#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ollama translator round-trip."""

import json

import pytest

from freellama.core.types import ChatResponseChunk
from freellama.translators.canonical_to_ollama import (
    aggregate_chat_response,
    chunk_to_ollama_payload,
    format_chat_stream,
)
from freellama.translators.ollama_to_canonical import (
    translate_chat_request,
    translate_embed_request,
    translate_format,
    translate_generate_request,
)


def test_translate_chat_request_basic():
    body = {
        "model":    "llama3",
        "messages": [{"role": "user", "content": "hi"}],
        "stream":   False,
        "options":  {"temperature": 0.7, "num_predict": 32},
    }
    request = translate_chat_request(body)
    assert request.model == "llama3"
    assert request.temperature == 0.7
    assert request.max_tokens == 32
    assert request.stream is False
    assert request.messages[0].role == "user"


def test_translate_generate_with_system():
    body = {"model": "llama3", "system": "You are helpful.", "prompt": "Hello", "stream": False}
    request = translate_generate_request(body)
    assert request.messages[0].role == "system"
    assert request.messages[1].content == "Hello"


def test_translate_embed_input_or_prompt():
    new = translate_embed_request({"model": "bge", "input": "a"})
    legacy = translate_embed_request({"model": "bge", "prompt": "a"})
    assert new.input == "a"
    assert legacy.input == "a"


def test_translate_format_variants():
    assert translate_format(None) is None
    assert translate_format("json") == {"type": "json_object"}
    schema = {"type": "object", "properties": {}}
    out = translate_format(schema)
    assert out["type"] == "json_schema"


def test_chunk_to_ollama_payload_done_carries_usage():
    chunk = ChatResponseChunk(
        delta_text="hello",
        finish_reason="stop",
        usage={"prompt_tokens": 4, "completion_tokens": 5},
    )
    payload = chunk_to_ollama_payload(chunk, "llama3")
    assert payload["done"] is True
    assert payload["message"]["content"] == "hello"
    assert payload["prompt_eval_count"] == 4
    assert payload["eval_count"] == 5


async def _aiter(items):
    for it in items:
        yield it


@pytest.mark.asyncio
async def test_format_chat_stream_emits_ndjson():
    chunks = [
        ChatResponseChunk(delta_text="hel"),
        ChatResponseChunk(delta_text="lo", finish_reason="stop"),
    ]
    out = b""
    async for line in format_chat_stream(_aiter(chunks), model="llama3"):
        out += line
    lines = [json.loads(line) for line in out.splitlines()]
    assert lines[0]["message"]["content"] == "hel"
    assert lines[-1]["done"] is True


@pytest.mark.asyncio
async def test_aggregate_chat_concatenates():
    chunks = [
        ChatResponseChunk(delta_text="he"),
        ChatResponseChunk(delta_text="llo", finish_reason="stop"),
    ]
    result = await aggregate_chat_response(_aiter(chunks), model="llama3")
    assert result["message"]["content"] == "hello"
    assert result["done"] is True
