#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Multi-key parsing and key-ring view."""

import os
import re
from dataclasses import dataclass, field

PROVIDER_NAMES = (
    "openrouter",
    "groq",
    "nvidia_nim",
    "huggingface",
    "cerebras",
    "cloudflare_wai",
    "ollama_backend",
)

ENV_PREFIX = {
    "openrouter":     "OPENROUTER_API_KEY",
    "groq":           "GROQ_API_KEY",
    "nvidia_nim":     "NVIDIA_NIM_API_KEY",
    "huggingface":    "HUGGINGFACE_API_KEY",
    "cerebras":       "CEREBRAS_API_KEY",
    "cloudflare_wai": "CLOUDFLARE_WAI_API_KEY",
    "ollama_backend": "OLLAMA_BACKEND_TOKEN",
}


def collect_keys_with_prefix(prefix: str, env: dict[str, str] | None = None) -> list[str]:
    """Find <PREFIX>, <PREFIX>_2, <PREFIX>_3, ... in env. Return in numeric order."""
    source = env if env is not None else dict(os.environ)
    primary = source.get(prefix, "")
    numbered: list[tuple[int, str]] = []
    pattern = re.compile(rf"^{re.escape(prefix)}_(\d+)$")
    for env_name, value in source.items():
        match = pattern.match(env_name)
        if match and value:
            numbered.append((int(match.group(1)), value))
    numbered.sort()
    result: list[str] = []
    if primary:
        result.append(primary)
    result.extend(value for _, value in numbered)
    return result


@dataclass(frozen=True)
class KeyRing:
    """Immutable view of provider keys at startup."""

    keys_by_provider: dict[str, list[str]] = field(default_factory=dict)

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "KeyRing":
        keys: dict[str, list[str]] = {}
        for provider, prefix in ENV_PREFIX.items():
            collected = collect_keys_with_prefix(prefix, env=env)
            if collected:
                keys[provider] = collected
        ollama_url = (env or os.environ).get("OLLAMA_BACKEND_URL")
        if ollama_url and "ollama_backend" not in keys:
            keys["ollama_backend"] = [""]
        return cls(keys_by_provider=keys)

    def get(self, provider: str) -> list[str]:
        return list(self.keys_by_provider.get(provider, []))

    def providers_with_keys(self) -> list[str]:
        return sorted(self.keys_by_provider.keys())

    def total_key_count(self) -> int:
        return sum(len(v) for v in self.keys_by_provider.values())


def mask_key(key: str) -> str:
    """Return last 4 chars only — never log full keys."""
    if not key:
        return "<empty>"
    if len(key) <= 4:
        return "…" + key
    return "…" + key[-4:]
