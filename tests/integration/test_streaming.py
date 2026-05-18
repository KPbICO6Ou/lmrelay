#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Cross-protocol streaming smoke: same canonical chunks render distinct wire formats."""

import json

from freellama.core.types import ChatResponseChunk


def test_ollama_ndjson_format(client):
    tc, stub = client
    stub.script = [
        ChatResponseChunk(delta_text="a"),
        ChatResponseChunk(delta_text="b", finish_reason="stop"),
    ]
    with tc.stream("POST", "/api/chat", json={
        "model":    "stub/stub-model",
        "messages": [{"role": "user", "content": "x"}],
        "stream":   True,
    }) as response:
        lines = [line for line in response.iter_lines() if line]
    for line in lines:
        json.loads(line)


def test_openai_sse_terminates_with_done(client):
    tc, stub = client
    stub.script = [
        ChatResponseChunk(delta_text="a"),
        ChatResponseChunk(delta_text="b", finish_reason="stop"),
    ]
    with tc.stream("POST", "/v1/chat/completions", json={
        "model":    "stub/stub-model",
        "messages": [{"role": "user", "content": "x"}],
        "stream":   True,
    }) as response:
        text = "".join(chunk.decode("utf-8") for chunk in response.iter_bytes())
    assert text.endswith("data: [DONE]\n\n")


def test_anthropic_sse_message_events(client):
    tc, stub = client
    stub.script = [ChatResponseChunk(delta_text="hi", finish_reason="stop")]
    with tc.stream("POST", "/anthropic/v1/messages", json={
        "model":      "stub/stub-model",
        "messages":   [{"role": "user", "content": "x"}],
        "stream":     True,
        "max_tokens": 5,
    }) as response:
        text = "".join(chunk.decode("utf-8") for chunk in response.iter_bytes())
    assert "event: message_start" in text
    assert "event: message_stop" in text
