#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Virtual model aliases. Each alias resolves to a ranked list of candidates."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from freellama.providers.base import BaseProvider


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
            "openrouter", "groq", "nvidia_nim", "cerebras",
            "huggingface", "cloudflare_wai", "ollama_backend",
        ),
    ),
    "fast": Alias(
        name="fast",
        description="lowest TTFT — prefers Groq/Cerebras",
        capability="chat",
        prefer_providers=("groq", "cerebras", "cloudflare_wai", "openrouter"),
    ),
    "quality": Alias(
        name="quality",
        description="widest catalog of strong models — prefers OpenRouter",
        capability="chat",
        prefer_providers=("openrouter", "nvidia_nim", "huggingface"),
    ),
    "coding": Alias(
        name="coding",
        description="code-tuned models with reliable tool_use",
        capability="tools",
        prefer_providers=("openrouter", "groq", "cerebras"),
        keyword_filter=("coder", "code", "qwen3-coder", "deepseek", "starcoder"),
    ),
    "vision": Alias(
        name="vision",
        description="multimodal models accepting image input",
        capability="vision",
        prefer_providers=("openrouter", "nvidia_nim", "ollama_backend"),
        keyword_filter=("vl", "vision", "llava", "qwen2.5-vl", "qwen2-vl"),
    ),
    "embed": Alias(
        name="embed",
        description="embedding-capable models",
        capability="embed",
        prefer_providers=("openrouter", "nvidia_nim", "huggingface"),
        keyword_filter=("embed", "bge", "e5", "nomic"),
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
    results: list[tuple[str, str]] = []
    for provider_name in alias.prefer_providers:
        provider = providers.get(provider_name)
        if not provider or not provider.supports(alias.capability):
            continue
        for model_id, lower in index.by_provider_lower.get(provider_name, ()):
            if keywords and not any(kw in lower for kw in keywords):
                continue
            results.append((provider_name, model_id))
    return results
