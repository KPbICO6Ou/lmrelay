#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Anthropic /v1/messages against a stub provider."""

from freellama.core.types import ChatResponseChunk


def test_messages_non_streaming(client):
    tc, stub = client
    stub.script = [ChatResponseChunk(delta_text="ok", finish_reason="stop")]
    response = tc.post("/anthropic/v1/messages", json={
        "model":      "stub/stub-model",
        "system":     "You are concise.",
        "messages":   [{"role": "user", "content": "hi"}],
        "max_tokens": 5,
    })
    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "message"
    assert body["content"][0]["text"] == "ok"
    assert body["stop_reason"] == "end_turn"


def test_messages_streaming(client):
    tc, stub = client
    stub.script = [
        ChatResponseChunk(delta_text="he"),
        ChatResponseChunk(delta_text="llo", finish_reason="stop"),
    ]
    with tc.stream("POST", "/anthropic/v1/messages", json={
        "model":      "stub/stub-model",
        "messages":   [{"role": "user", "content": "hi"}],
        "stream":     True,
        "max_tokens": 5,
    }) as response:
        body = b""
        for chunk in response.iter_bytes():
            body += chunk
    text = body.decode("utf-8")
    assert "event: message_start" in text
    assert "event: content_block_delta" in text
    assert "event: message_stop" in text
