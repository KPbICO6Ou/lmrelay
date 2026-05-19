#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Resolve a user-facing model name to provider+model candidates."""

from collections.abc import Iterator
from typing import TYPE_CHECKING

# Local imports
from freellama.core.aliases import ALIASES, resolve_alias
from freellama.core.catalog_index import get_catalog_index

if TYPE_CHECKING:
    from freellama.providers.base import BaseProvider

OLLAMA_STYLE_MAP: dict[str, list[str]] = {
    "llama3":      ["meta-llama/llama-3.3-70b-instruct:free", "llama-3.3-70b-versatile"],
    "llama3.1":    ["meta-llama/llama-3.1-70b-instruct:free", "llama-3.1-70b-versatile"],
    "llama3:8b":   ["meta-llama/llama-3.1-8b-instruct:free",  "llama-3.1-8b-instant"],
    "llama3.2":    ["meta-llama/llama-3.2-3b-instruct:free"],
    "qwen3":       ["qwen/qwen3-32b:free", "qwen-3-32b"],
    "qwen3-coder": ["qwen/qwen3-coder:free"],
    "qwen2.5":     ["qwen/qwen-2.5-72b-instruct:free"],
    "deepseek":    ["deepseek/deepseek-r1:free", "deepseek-r1-distill-llama-70b"],
    "deepseek-r1": ["deepseek/deepseek-r1:free"],
    "mistral":     ["mistralai/mistral-small:free"],
    "gemma3":      ["google/gemma-3-27b-it:free", "gemma2-9b-it"],
    "gemma2":      ["google/gemma-2-9b-it:free", "gemma2-9b-it"],
    "phi3":        ["microsoft/phi-3-mini-128k-instruct:free"],
    "llava":       ["llava-hf/llava-1.5-7b-hf"],
    "gemini":          ["gemini-3-flash", "gemini-3-flash-preview",
                        "gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash"],
    "gemini-flash":    ["gemini-3-flash", "gemini-3-flash-preview",
                        "gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash"],
    "gemini-pro":      ["gemini-3-pro", "gemini-2.5-pro"],
    "gemini-3":        ["gemini-3-pro", "gemini-3-flash", "gemini-3-flash-preview"],
    "gemini-2.5":      ["gemini-2.5-pro", "gemini-2.5-flash"],
    "gemini-2.0":      ["gemini-2.0-flash"],
    "gemini-1.5":      ["gemini-1.5-pro", "gemini-1.5-flash"],
}


def resolve_model_name(
    model_name: str,
    providers: "dict[str, BaseProvider]",
) -> Iterator[tuple[str, str]]:
    """Yield (provider_name, provider_model_id) pairs for any of three name forms."""
    if model_name in ALIASES:
        yield from resolve_alias(model_name, providers)
        return

    index = get_catalog_index(providers)

    if "/" in model_name:
        head, _, rest = model_name.partition("/")
        if head in providers:
            yield (head, rest)
            return
        yield from index.by_id.get(model_name, ())

    short_candidates = OLLAMA_STYLE_MAP.get(model_name, [])
    for candidate in short_candidates:
        yield from index.by_id.get(candidate, ())
        yield from index.by_slash_tail.get(candidate, ())

    if "/" not in model_name and model_name not in ALIASES and not short_candidates:
        yield from index.by_id.get(model_name, ())
