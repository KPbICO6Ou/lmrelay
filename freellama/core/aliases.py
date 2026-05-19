#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Virtual model aliases. Each alias resolves to a ranked list of candidates."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from freellama.providers.base import BaseProvider


EMBEDDING_NAME_TOKENS = (
    "embedding", "text-embedding",
    "bge-", "/bge-", "e5-", "/e5-",
    "nomic-embed",
)


def model_task(model: dict) -> str:
    """Return 'chat' or 'embedding' for a model dict.

    Honours an explicit `task` field if the provider set one (Gemini
    does). Otherwise falls back to a substring heuristic on the model
    id covering the common embedding families (BGE, E5, Nomic, OpenAI
    text-embedding, anything containing 'embedding').
    """
    task = model.get("task")
    if isinstance(task, str) and task:
        return task
    lower = (model.get("id") or "").lower()
    if any(token in lower for token in EMBEDDING_NAME_TOKENS):
        return "embedding"
    return "chat"


@dataclass(frozen=True)
class Alias:
    name: str
    description: str
    capability: str
    prefer_providers: tuple[str, ...]
    keyword_filter: tuple[str, ...] = ()


ALIASES: dict[str, Alias] = {
    "free": Alias(
        name="free",
        description="any free model, health-sorted",
        capability="chat",
        prefer_providers=(
            "openrouter", "groq", "gemini", "nvidia_nim", "cerebras",
            "huggingface", "cloudflare_wai", "ollama_backend",
        ),
    ),
    "fast": Alias(
        name="fast",
        description="lowest TTFT — prefers Groq/Cerebras/Gemini Flash",
        capability="chat",
        prefer_providers=("groq", "cerebras", "gemini", "cloudflare_wai", "openrouter"),
    ),
    "quality": Alias(
        name="quality",
        description="widest catalog of strong models — prefers OpenRouter/Gemini Pro",
        capability="chat",
        prefer_providers=("openrouter", "gemini", "nvidia_nim", "huggingface"),
    ),
    "coding": Alias(
        name="coding",
        description="code-tuned models with reliable tool_use",
        capability="tools",
        prefer_providers=("openrouter", "groq", "cerebras", "gemini"),
        keyword_filter=(
            "coder", "code", "qwen3-coder", "deepseek", "starcoder",
            "gemini-2.5-pro", "gemini-3-pro",
        ),
    ),
    "vision": Alias(
        name="vision",
        description="multimodal models accepting image input",
        capability="vision",
        prefer_providers=("openrouter", "gemini", "nvidia_nim", "ollama_backend"),
        keyword_filter=(
            "vl", "vision", "llava", "qwen2.5-vl", "qwen2-vl",
            "gemini-1.5-flash", "gemini-1.5-pro",
            "gemini-2.0-flash",
            "gemini-2.5-flash", "gemini-2.5-pro",
            "gemini-3-flash", "gemini-3-pro",
        ),
    ),
    "embed": Alias(
        name="embed",
        description="embedding-capable models",
        capability="embed",
        prefer_providers=("openrouter", "gemini", "nvidia_nim", "huggingface"),
        keyword_filter=("embed", "bge", "e5", "nomic", "text-embedding"),
    ),
}


def resolve_alias(
    alias_name: str,
    providers: "dict[str, BaseProvider]",
) -> list[tuple[str, str]]:
    """Return [(provider_name, provider_model_id), ...] for an alias."""
    from freellama.core.catalog_index import get_catalog_index

    alias = ALIASES.get(alias_name)
    if not alias:
        return []
    index = get_catalog_index(providers)
    keywords = alias.keyword_filter
    want_embed = alias.capability == "embed"
    results: list[tuple[str, str]] = []
    for provider_name in alias.prefer_providers:
        provider = providers.get(provider_name)
        if not provider or not provider.supports(alias.capability):
            continue
        for model_id, model in index.by_provider.get(provider_name, {}).items():
            task = model_task(model)
            if want_embed and task != "embedding":
                continue
            if not want_embed and task == "embedding":
                continue
            lower = model_id.lower()
            if keywords and not any(kw in lower for kw in keywords):
                continue
            results.append((provider_name, model_id))
    return results
