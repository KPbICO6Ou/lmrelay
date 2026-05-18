#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""OpenAI /v1/* routes."""

import logging
import time

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, StreamingResponse

# Local imports
from freellama.core.aliases import ALIASES
from freellama.core.catalog_index import get_catalog_index
from freellama.core.router import dispatch_chat, dispatch_embed
from freellama.translators.canonical_to_openai import (
    aggregate_chat_response,
    format_chat_stream,
)
from freellama.translators.openai_to_canonical import (
    translate_chat_request,
    translate_completion_request,
    translate_embeddings_request,
)

logger = logging.getLogger(__name__)
router = APIRouter()


def _build_models_payload(index) -> dict:
    data: list[dict] = []
    for provider_name, mid, _meta in index.items:
        data.append({
            "id":       f"{provider_name}/{mid}",
            "object":   "model",
            "created":  0,
            "owned_by": provider_name,
        })
    for alias_name in ALIASES:
        data.append({
            "id":       alias_name,
            "object":   "model",
            "created":  0,
            "owned_by": "freellama",
        })
    return {"object": "list", "data": data}


@router.get("/models")
async def models(request: Request) -> dict:
    state = request.app.state
    index = get_catalog_index(state.providers)
    cached = getattr(state, "openai_models_cache", None)
    if cached is not None and cached[0] is index:
        return cached[1]
    payload = _build_models_payload(index)
    state.openai_models_cache = (index, payload)
    return payload


@router.post("/chat/completions")
async def chat_completions(request: Request):
    body = await request.json()
    canonical = translate_chat_request(body)
    state = request.app.state
    chunks = dispatch_chat(
        canonical, state.providers, state.key_ring, state.cooldown, state.health,
    )
    if canonical.stream:
        return StreamingResponse(
            format_chat_stream(chunks, model=canonical.model),
            media_type="text/event-stream",
        )
    payload = await aggregate_chat_response(chunks, model=canonical.model)
    return JSONResponse(payload)


@router.post("/completions")
async def legacy_completions(request: Request):
    body = await request.json()
    canonical = translate_completion_request(body)
    state = request.app.state
    chunks = dispatch_chat(
        canonical, state.providers, state.key_ring, state.cooldown, state.health,
    )
    if canonical.stream:
        return StreamingResponse(
            format_chat_stream(chunks, model=canonical.model),
            media_type="text/event-stream",
        )
    aggregated = await aggregate_chat_response(chunks, model=canonical.model)
    choices = aggregated.get("choices") or []
    text = ""
    finish_reason = "stop"
    if choices:
        choice = choices[0]
        message = choice.get("message") or {}
        text = message.get("content", "")
        finish_reason = choice.get("finish_reason") or "stop"
    return JSONResponse({
        "id":      aggregated.get("id", ""),
        "object":  "text_completion",
        "created": int(time.time()),
        "model":   canonical.model,
        "choices": [{
            "text":          text,
            "index":         0,
            "finish_reason": finish_reason,
        }],
        "usage":   aggregated.get("usage"),
    })


@router.post("/embeddings")
async def embeddings(request: Request) -> JSONResponse:
    body = await request.json()
    canonical = translate_embeddings_request(body)
    state = request.app.state
    result = await dispatch_embed(
        canonical, state.providers, state.key_ring, state.cooldown, state.health,
    )
    return JSONResponse({
        "object": "list",
        "model":  result.model,
        "data": [
            {"object": "embedding", "index": i, "embedding": v}
            for i, v in enumerate(result.embeddings)
        ],
        "usage": result.usage or {},
    })
