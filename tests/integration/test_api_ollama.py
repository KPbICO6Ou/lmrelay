#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ollama /api/* routes against a stub provider."""

import json

from freellama.core.types import ChatResponseChunk


def test_version(client):
    tc, _ = client
    response = tc.get("/api/version")
    assert response.status_code == 200
    assert "freellama" in response.json()["version"]


def test_tags_includes_aliases(client):
    tc, _ = client
    response = tc.get("/api/tags")
    assert response.status_code == 200
    names = [m["name"] for m in response.json()["models"]]
    assert "free" in names
    assert "stub/stub-model" in names


def test_ps_empty(client):
    tc, _ = client
    response = tc.get("/api/ps")
    assert response.status_code == 200
    assert response.json() == {"models": []}


def test_chat_non_streaming(client):
    tc, stub = client
    stub.script = [ChatResponseChunk(delta_text="hello", finish_reason="stop")]
    response = tc.post("/api/chat", json={
        "model":    "stub/stub-model",
        "messages": [{"role": "user", "content": "hi"}],
        "stream":   False,
    })
    assert response.status_code == 200
    payload = response.json()
    assert payload["message"]["content"] == "hello"
    assert payload["done"] is True


def test_chat_streaming(client):
    tc, stub = client
    stub.script = [
        ChatResponseChunk(delta_text="hel"),
        ChatResponseChunk(delta_text="lo", finish_reason="stop"),
    ]
    with tc.stream("POST", "/api/chat", json={
        "model":    "stub/stub-model",
        "messages": [{"role": "user", "content": "hi"}],
        "stream":   True,
    }) as response:
        lines = [json.loads(line) for line in response.iter_lines() if line]
    assert lines[0]["message"]["content"] == "hel"
    assert lines[-1]["done"] is True


def test_generate_non_streaming(client):
    tc, stub = client
    stub.script = [ChatResponseChunk(delta_text="42", finish_reason="stop")]
    response = tc.post("/api/generate", json={
        "model":  "stub/stub-model",
        "prompt": "What's 6*7?",
        "stream": False,
    })
    assert response.status_code == 200
    assert response.json()["response"] == "42"


def test_embed(client):
    tc, _ = client
    response = tc.post("/api/embed", json={"model": "stub/stub-model", "input": "x"})
    assert response.status_code == 200
    assert response.json()["embeddings"] == [[0.1, 0.2]]


def test_unsupported_endpoints_return_501(client):
    tc, _ = client
    assert tc.post("/api/push").status_code == 501


def test_pull_is_stubbed_to_success(client):
    tc, _ = client
    response = tc.post("/api/pull", json={"name": "anything"})
    assert response.status_code == 200
    assert response.json()["status"] == "success"


def test_request_id_header(client):
    tc, _ = client
    response = tc.get("/api/version")
    assert response.headers.get("X-Freellama-Request-Id")
