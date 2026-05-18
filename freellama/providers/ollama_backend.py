#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Local Ollama as a backend provider. Talks Ollama wire format upstream."""

import json
import logging
import os
from collections.abc import AsyncIterator
from typing import Any

import httpx

# Local imports
from freellama.core.errors import CanonicalError
from freellama.core.types import (
    ChatMessage,
    ChatRequest,
    ChatResponseChunk,
    EmbeddingRequest,
    EmbeddingResponse,
)
from freellama.providers.base import BaseProvider
from freellama.providers.openai_compat import classify_http_error, classify_transport_error

logger = logging.getLogger(__name__)


def serialize_messages(messages: list[ChatMessage]) -> list[dict]:
    out: list[dict] = []
    for m in messages:
        record: dict[str, Any] = {"role": m.role, "content": m.content or ""}
        if m.tool_calls:
            record["tool_calls"] = m.tool_calls
        out.append(record)
    return out


def build_options(request: ChatRequest) -> dict:
    opts: dict = {}
    if request.temperature is not None:
        opts["temperature"] = request.temperature
    if request.top_p is not None:
        opts["top_p"] = request.top_p
    if request.max_tokens is not None:
        opts["num_predict"] = request.max_tokens
    if request.stop:
        opts["stop"] = request.stop
    if request.seed is not None:
        opts["seed"] = request.seed
    return opts


class OllamaBackendProvider(BaseProvider):
    name = "ollama_backend"

    def __init__(self, http: httpx.AsyncClient):
        self.http = http
        self.catalog: list[dict] = []
        self.base_url = os.getenv("OLLAMA_BACKEND_URL") or "http://127.0.0.1:11435"

    def supports(self, capability: str) -> bool:
        return capability in {"chat", "stream", "tools", "embed", "vision", "json"}

    def list_models(self) -> list[dict]:
        return list(self.catalog)

    async def refresh_catalog(self, api_key: str) -> None:
        try:
            response = await self.http.get(f"{self.base_url}/api/tags", timeout=15)
        except Exception as exc:
            self.catalog = []
            logger.debug(f"ollama_backend: catalog unreachable: {type(exc).__name__}: {exc}")
            return
        if response.status_code != 200:
            self.catalog = []
            return
        models = response.json().get("models", [])
        self.catalog = [{"id": m.get("name"), "context_length": m.get("context_length", 0)} for m in models if m.get("name")]

    async def stream_chat(
        self,
        request: ChatRequest,
        api_key: str,
        provider_model_id: str,
    ) -> AsyncIterator[ChatResponseChunk]:
        body: dict[str, Any] = {
            "model":    provider_model_id,
            "messages": serialize_messages(request.messages),
            "stream":   request.stream,
        }
        options = build_options(request)
        if options:
            body["options"] = options
        if request.tools:
            body["tools"] = [{"type": t.type, "function": t.function} for t in request.tools]
        if request.response_format and request.response_format.get("type") == "json_object":
            body["format"] = "json"
        elif request.response_format and request.response_format.get("type") == "json_schema":
            body["format"] = (request.response_format.get("json_schema") or {}).get("schema", {})

        try:
            if request.stream:
                async with self.http.stream(
                    "POST", f"{self.base_url}/api/chat",
                    json=body, timeout=None,
                ) as response:
                    if response.status_code != 200:
                        await response.aread()
                        raise classify_http_error(response, self.name)
                    async for line in response.aiter_lines():
                        if not line:
                            continue
                        try:
                            payload = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        yield self._parse_chunk(payload, provider_model_id)
            else:
                response = await self.http.post(
                    f"{self.base_url}/api/chat", json=body, timeout=None,
                )
                if response.status_code != 200:
                    raise classify_http_error(response, self.name)
                yield self._parse_chunk(response.json(), provider_model_id, force_finish=True)
        except CanonicalError:
            raise
        except Exception as exc:
            raise classify_transport_error(exc, self.name) from exc

    def _parse_chunk(self, payload: dict, model: str, force_finish: bool = False) -> ChatResponseChunk:
        message = payload.get("message") or {}
        text = message.get("content", "") or ""
        tool_calls = message.get("tool_calls") or []
        done = payload.get("done", False) or force_finish
        usage: dict | None = None
        if done:
            usage = {
                "prompt_tokens":     payload.get("prompt_eval_count", 0),
                "completion_tokens": payload.get("eval_count", 0),
                "total_tokens":      payload.get("prompt_eval_count", 0) + payload.get("eval_count", 0),
            }
        return ChatResponseChunk(
            model=model,
            delta_text=text,
            delta_tool_calls=tool_calls,
            finish_reason="stop" if done else None,
            usage=usage,
        )

    async def embed(
        self,
        request: EmbeddingRequest,
        api_key: str,
        provider_model_id: str,
    ) -> EmbeddingResponse:
        inputs = request.input if isinstance(request.input, list) else [request.input]
        embeddings: list[list[float]] = []
        for text in inputs:
            try:
                response = await self.http.post(
                    f"{self.base_url}/api/embed",
                    json={"model": provider_model_id, "input": text},
                    timeout=60,
                )
            except Exception as exc:
                raise classify_transport_error(exc, self.name) from exc
            if response.status_code != 200:
                raise classify_http_error(response, self.name)
            data = response.json()
            vecs = data.get("embeddings") or [data.get("embedding")]
            if vecs and vecs[0]:
                embeddings.append(list(vecs[0]))
        return EmbeddingResponse(model=provider_model_id, embeddings=embeddings)
