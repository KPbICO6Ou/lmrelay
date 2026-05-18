#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Shared OpenAI-compatible upstream call helpers used by most providers."""

import logging
from collections.abc import AsyncIterator
from typing import Any

import httpx

# Local imports
from freellama.core.errors import CanonicalError, ErrorClass
from freellama.core.types import (
    ChatRequest,
    ChatResponseChunk,
    EmbeddingRequest,
    EmbeddingResponse,
)
from freellama.translators.canonical_to_openai import (
    parse_chat_response,
    parse_chat_stream_chunk,
    serialize_chat_request,
)
from freellama.translators.stream_framing import parse_sse_data_line

logger = logging.getLogger(__name__)


def classify_http_error(response: httpx.Response, provider: str) -> CanonicalError:
    """Map an upstream HTTP error to a canonical error class."""
    status = response.status_code
    body_text = ""
    code = ""
    try:
        body = response.json()
        if isinstance(body, dict):
            err = body.get("error")
            if isinstance(err, dict):
                body_text = str(err.get("message", "")) or str(err.get("code", ""))
                code = str(err.get("code", "") or err.get("type", ""))
            elif isinstance(err, str):
                body_text = err
            else:
                body_text = str(body.get("message", "")) or str(body)[:200]
    except (ValueError, KeyError):
        try:
            body_text = response.text[:300]
        except Exception:
            body_text = ""

    lower = body_text.lower()

    if status == 401:
        return CanonicalError(ErrorClass.AUTH, status, body_text or f"{provider}: auth failed")
    if status == 429:
        if "quota" in lower or "exceeded" in lower or "daily" in lower:
            return CanonicalError(ErrorClass.QUOTA_EXHAUSTED, status, body_text)
        return CanonicalError(ErrorClass.RATE_LIMIT, status, body_text or f"{provider}: rate limited")
    if status in (402, 403) and ("credit" in lower or "quota" in lower or "payment" in lower):
        return CanonicalError(ErrorClass.QUOTA_EXHAUSTED, status, body_text)
    if status == 404 or "model_not_found" in (code or "") or "unknown model" in lower or "not found" in lower:
        return CanonicalError(ErrorClass.MODEL_NOT_FOUND, status, body_text or f"{provider}: model not found")
    if 500 <= status < 600:
        return CanonicalError(ErrorClass.UPSTREAM_5XX, status, body_text or f"{provider}: server error")
    if status == 408:
        return CanonicalError(ErrorClass.TIMEOUT, status, body_text or f"{provider}: timeout")
    return CanonicalError(ErrorClass.UNKNOWN, status, body_text or f"{provider}: HTTP {status}")


def classify_transport_error(exc: Exception, provider: str) -> CanonicalError:
    if isinstance(exc, httpx.TimeoutException):
        return CanonicalError(ErrorClass.TIMEOUT, None, f"{provider}: {type(exc).__name__}")
    if isinstance(exc, httpx.RequestError):
        return CanonicalError(ErrorClass.TRANSPORT, None, f"{provider}: {type(exc).__name__}: {exc}")
    return CanonicalError(ErrorClass.UNKNOWN, None, f"{provider}: {type(exc).__name__}: {exc}")


async def stream_chat_openai_compatible(
    http: httpx.AsyncClient,
    request: ChatRequest,
    api_key: str,
    provider_model_id: str,
    base_url: str,
    provider: str,
    extra_headers: dict[str, str] | None = None,
    timeout: float | None = None,
) -> AsyncIterator[ChatResponseChunk]:
    """Run a streaming chat completion against an OpenAI-compatible endpoint."""
    body = serialize_chat_request(request, override_model=provider_model_id)
    body["stream"] = True
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type":  "application/json",
        "Accept":        "text/event-stream",
    }
    if extra_headers:
        headers.update(extra_headers)

    try:
        async with http.stream(
            "POST", f"{base_url}/chat/completions",
            json=body, headers=headers, timeout=timeout,
        ) as response:
            if response.status_code != 200:
                await response.aread()
                raise classify_http_error(response, provider)
            async for line in response.aiter_lines():
                if not line:
                    continue
                if line.startswith(":"):
                    continue
                parsed = parse_sse_data_line(line)
                if parsed is None:
                    continue
                yield parse_chat_stream_chunk(parsed, model=provider_model_id)
    except CanonicalError:
        raise
    except Exception as exc:
        raise classify_transport_error(exc, provider) from exc


async def chat_openai_compatible_nonstream(
    http: httpx.AsyncClient,
    request: ChatRequest,
    api_key: str,
    provider_model_id: str,
    base_url: str,
    provider: str,
    extra_headers: dict[str, str] | None = None,
    timeout: float | None = None,
) -> AsyncIterator[ChatResponseChunk]:
    """Run a non-streaming chat completion. Yields a single canonical chunk."""
    body = serialize_chat_request(request, override_model=provider_model_id)
    body["stream"] = False
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type":  "application/json",
    }
    if extra_headers:
        headers.update(extra_headers)
    try:
        response = await http.post(
            f"{base_url}/chat/completions",
            json=body, headers=headers, timeout=timeout,
        )
    except Exception as exc:
        raise classify_transport_error(exc, provider) from exc
    if response.status_code != 200:
        raise classify_http_error(response, provider)
    try:
        data = response.json()
    except ValueError as exc:
        raise CanonicalError(ErrorClass.UNKNOWN, response.status_code, f"{provider}: invalid JSON") from exc
    yield parse_chat_response(data, model=provider_model_id)


async def embed_openai_compatible(
    http: httpx.AsyncClient,
    request: EmbeddingRequest,
    api_key: str,
    provider_model_id: str,
    base_url: str,
    provider: str,
    extra_headers: dict[str, str] | None = None,
    timeout: float | None = None,
) -> EmbeddingResponse:
    body: dict[str, Any] = {"model": provider_model_id, "input": request.input}
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type":  "application/json",
    }
    if extra_headers:
        headers.update(extra_headers)
    try:
        response = await http.post(
            f"{base_url}/embeddings",
            json=body, headers=headers, timeout=timeout,
        )
    except Exception as exc:
        raise classify_transport_error(exc, provider) from exc
    if response.status_code != 200:
        raise classify_http_error(response, provider)
    data = response.json()
    embeddings = [item["embedding"] for item in data.get("data", []) if "embedding" in item]
    return EmbeddingResponse(
        model=data.get("model", provider_model_id),
        embeddings=embeddings,
        usage=data.get("usage"),
    )
