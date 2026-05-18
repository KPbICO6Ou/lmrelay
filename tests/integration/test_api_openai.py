#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""OpenAI /v1/* routes against a stub provider."""

import json

from freellama.core.types import ChatResponseChunk


def test_models_includes_aliases(client):
    tc, _ = client
    response = tc.get("/v1/models")
    assert response.status_code == 200
    ids = [m["id"] for m in response.json()["data"]]
    assert "free" in ids
    assert "stub/stub-model" in ids


def test_chat_completions_non_streaming(client):
    tc, stub = client
    stub.script = [ChatResponseChunk(delta_text="ok", finish_reason="stop")]
    response = tc.post("/v1/chat/completions", json={
        "model":    "stub/stub-model",
        "messages": [{"role": "user", "content": "hi"}],
    })
    assert response.status_code == 200
    body = response.json()
    assert body["object"] == "chat.completion"
    assert body["choices"][0]["message"]["content"] == "ok"


def test_chat_completions_streaming(client):
    tc, stub = client
    stub.script = [
        ChatResponseChunk(delta_text="he"),
        ChatResponseChunk(delta_text="llo", finish_reason="stop"),
    ]
    with tc.stream("POST", "/v1/chat/completions", json={
        "model":    "stub/stub-model",
        "messages": [{"role": "user", "content": "hi"}],
        "stream":   True,
    }) as response:
        chunks: list[str] = []
        for line in response.iter_lines():
            if not line:
                continue
            assert line.startswith("data:")
            payload = line[len("data:"):].strip()
            if payload == "[DONE]":
                break
            chunks.append(payload)
    decoded = [json.loads(c) for c in chunks]
    text = "".join(c["choices"][0]["delta"].get("content", "") for c in decoded)
    assert "hello" in text


def test_legacy_completions(client):
    tc, stub = client
    stub.script = [ChatResponseChunk(delta_text="answer", finish_reason="stop")]
    response = tc.post("/v1/completions", json={
        "model":  "stub/stub-model",
        "prompt": "Q?",
    })
    assert response.status_code == 200
    assert response.json()["choices"][0]["text"] == "answer"


def test_embeddings(client):
    tc, _ = client
    response = tc.post("/v1/embeddings", json={"model": "stub/stub-model", "input": "x"})
    assert response.status_code == 200
    assert response.json()["data"][0]["embedding"] == [0.1, 0.2]
