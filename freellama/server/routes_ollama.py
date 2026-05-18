#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ollama /api/* routes."""

import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, StreamingResponse

# Local imports
from freellama import __version__
from freellama.core.aliases import ALIASES
from freellama.core.catalog_index import CatalogIndex, get_catalog_index
from freellama.core.router import dispatch_chat, dispatch_embed
from freellama.translators.canonical_to_ollama import (
    aggregate_chat_response,
    aggregate_generate_response,
    format_chat_stream,
    format_generate_stream,
)
from freellama.translators.ollama_to_canonical import (
    translate_chat_request,
    translate_embed_request,
    translate_generate_request,
)

logger = logging.getLogger(__name__)
router = APIRouter()


def _build_tags_payload(index: CatalogIndex) -> dict:
    models: list[dict] = []
    for provider_name, model_id, m in index.items:
        ollama_name = f"{provider_name}/{model_id}"
        models.append({
            "name":        ollama_name,
            "model":       ollama_name,
            "size":        0,
            "modified_at": "1970-01-01T00:00:00Z",
            "digest":      "freellama:" + provider_name,
            "details": {
                "format":             "remote",
                "family":             provider_name,
                "parameter_size":     str(m.get("context_length", "?")) + " ctx",
                "quantization_level": "n/a",
            },
        })
    for alias_name, _alias in ALIASES.items():
        models.append({
            "name":        alias_name,
            "model":       alias_name,
            "size":        0,
            "modified_at": "1970-01-01T00:00:00Z",
            "digest":      "freellama:alias:" + alias_name,
            "details": {
                "format":             "alias",
                "family":             "virtual",
                "parameter_size":     "auto",
                "quantization_level": "n/a",
            },
        })
    return {"models": models}


def build_tags_response(providers: dict) -> dict:
    """Public helper (kept for backwards compatibility with tests)."""
    return _build_tags_payload(get_catalog_index(providers))


@router.get("/version")
async def version() -> dict:
    return {"version": f"freellama-{__version__}"}


@router.get("/tags")
async def tags(request: Request) -> dict:
    state = request.app.state
    index = get_catalog_index(state.providers)
    cached = getattr(state, "ollama_tags_cache", None)
    if cached is not None and cached[0] is index:
        return cached[1]
    payload = _build_tags_payload(index)
    state.ollama_tags_cache = (index, payload)
    return payload


@router.post("/show")
async def show(request: Request) -> JSONResponse:
    body = await request.json()
    name = body.get("name") or body.get("model") or ""
    providers = request.app.state.providers
    index = get_catalog_index(providers)
    if "/" in name:
        prov_name, _, mid = name.partition("/")
        prov_models = index.by_provider.get(prov_name)
        if prov_models is not None and mid in prov_models:
            m = prov_models[mid]
            return JSONResponse({
                "license":   "see provider",
                "modelfile": f"FROM {name}",
                "parameters": "",
                "template":  "",
                "details": {
                    "format":             "remote",
                    "family":             prov_name,
                    "parameter_size":     str(m.get("context_length", "?")) + " ctx",
                    "quantization_level": "n/a",
                },
            })
    matches = index.by_id.get(name)
    if matches:
        prov_name, mid = matches[0]
        m = index.by_provider[prov_name][mid]
        return JSONResponse({
            "license":   "see provider",
            "modelfile": f"FROM {name}",
            "parameters": "",
            "template":  "",
            "details": {
                "format":             "remote",
                "family":             prov_name,
                "parameter_size":     str(m.get("context_length", "?")) + " ctx",
                "quantization_level": "n/a",
            },
        })
    if name in ALIASES:
        alias = ALIASES[name]
        return JSONResponse({
            "license":   "see provider",
            "modelfile": f"FROM {name}",
            "parameters": "",
            "template":  "",
            "details": {
                "format":             "alias",
                "family":             "virtual",
                "parameter_size":     "auto",
                "quantization_level": "n/a",
                "description":        alias.description,
            },
        })
    return JSONResponse({"error": f"model '{name}' not found"}, status_code=404)


@router.get("/ps")
async def ps() -> dict:
    return {"models": []}


@router.post("/chat")
async def chat(request: Request):
    body = await request.json()
    canonical = translate_chat_request(body)
    state = request.app.state
    chunks = dispatch_chat(
        canonical, state.providers, state.key_ring, state.cooldown, state.health,
    )
    if canonical.stream:
        return StreamingResponse(
            format_chat_stream(chunks, model=canonical.model),
            media_type="application/x-ndjson",
        )
    payload = await aggregate_chat_response(chunks, model=canonical.model)
    return JSONResponse(payload)


@router.post("/generate")
async def generate(request: Request):
    body = await request.json()
    canonical = translate_generate_request(body)
    state = request.app.state
    chunks = dispatch_chat(
        canonical, state.providers, state.key_ring, state.cooldown, state.health,
    )
    if canonical.stream:
        return StreamingResponse(
            format_generate_stream(chunks, model=canonical.model),
            media_type="application/x-ndjson",
        )
    payload = await aggregate_generate_response(chunks, model=canonical.model)
    return JSONResponse(payload)


@router.post("/embed")
@router.post("/embeddings")
async def embed(request: Request) -> JSONResponse:
    body = await request.json()
    canonical = translate_embed_request(body)
    state = request.app.state
    result = await dispatch_embed(
        canonical, state.providers, state.key_ring, state.cooldown, state.health,
    )
    return JSONResponse({
        "model":      result.model,
        "embeddings": result.embeddings,
    })


@router.post("/pull")
async def pull(request: Request) -> JSONResponse:
    body = await request.json()
    return JSONResponse({"status": "success", "model": body.get("name", "")})


@router.post("/push")
async def push() -> JSONResponse:
    return JSONResponse(
        {"error": "freellama does not host models locally; /api/push is not supported"},
        status_code=501,
    )


@router.delete("/delete")
async def delete_model() -> JSONResponse:
    return JSONResponse({"error": "not supported"}, status_code=501)


@router.post("/copy")
async def copy_model() -> JSONResponse:
    return JSONResponse({"error": "not supported"}, status_code=501)


@router.post("/create")
async def create_model() -> JSONResponse:
    return JSONResponse({"error": "not supported"}, status_code=501)
