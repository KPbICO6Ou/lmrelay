#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Multi-key parsing, key-ring view, per-key model filter.

Each credential is a KeyEntry that may carry an allow-list of model
patterns (fnmatch globs). The router consults this allow-list when it
assembles the chain — a (provider, key, model) triple is only included
if either:

  - the key has no allow-list (the default — backward compatible), or
  - at least one pattern in the allow-list matches the model id.

TOML keys are merged with env-var keys (toml first, env extras
appended; dedup by api_key). Special fields:

  - cloudflare_wai.account_id  → propagates to CLOUDFLARE_ACCOUNT_ID
  - ollama_backend.base_url    → propagates to OLLAMA_BACKEND_URL
"""

import fnmatch
import os
import re
from dataclasses import dataclass, field

# Local imports
from freellama.core.toml_config import (
    extract_provider_field,
    extract_provider_key_entries,
    load_toml_data,
)

PROVIDER_NAMES = (
    "openrouter",
    "groq",
    "nvidia_nim",
    "huggingface",
    "cerebras",
    "cloudflare_wai",
    "gemini",
    "ollama_backend",
)

ENV_PREFIX = {
    "openrouter":     "OPENROUTER_API_KEY",
    "groq":           "GROQ_API_KEY",
    "nvidia_nim":     "NVIDIA_NIM_API_KEY",
    "huggingface":    "HUGGINGFACE_API_KEY",
    "cerebras":       "CEREBRAS_API_KEY",
    "cloudflare_wai": "CLOUDFLARE_WAI_API_KEY",
    "gemini":         "GEMINI_API_KEY",
    "ollama_backend": "OLLAMA_BACKEND_TOKEN",
}


@dataclass(frozen=True)
class KeyEntry:
    """One credential. `models_allow` empty = no filter (all models eligible)."""

    api_key: str
    label: str | None = None
    models_allow: tuple[str, ...] = ()

    def allows_model(self, model_id: str) -> bool:
        if not self.models_allow:
            return True
        return any(fnmatch.fnmatchcase(model_id, pattern) for pattern in self.models_allow)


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


def merge_keys(toml_keys: list[str], env_keys: list[str]) -> list[str]:
    seen: set[str] = set()
    merged: list[str] = []
    for k in toml_keys + env_keys:
        if k and k not in seen:
            seen.add(k)
            merged.append(k)
    return merged


def build_key_entry(raw: dict) -> KeyEntry | None:
    """Build a KeyEntry from one raw [[provider.X.keys]] table. Returns None if no api_key."""
    api_key = raw.get("api_key")
    if not isinstance(api_key, str) or not api_key:
        return None
    label_raw = raw.get("label")
    label = label_raw if isinstance(label_raw, str) and label_raw else None
    models_raw = raw.get("models") or []
    if not isinstance(models_raw, list):
        models_raw = []
    models_allow = tuple(str(p) for p in models_raw if isinstance(p, str) and p)
    return KeyEntry(api_key=api_key, label=label, models_allow=models_allow)


@dataclass(frozen=True)
class KeyRing:
    """Immutable view of provider credentials.

    Two parallel maps are kept so both legacy `keys_by_provider` callers
    and the new `entries_by_provider` callers Just Work; __post_init__
    derives whichever side was not supplied.
    """

    keys_by_provider: dict[str, list[str]] = field(default_factory=dict)
    entries_by_provider: dict[str, list[KeyEntry]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.entries_by_provider and self.keys_by_provider:
            derived_entries: dict[str, list[KeyEntry]] = {
                p: [KeyEntry(api_key=k) for k in keys]
                for p, keys in self.keys_by_provider.items()
            }
            object.__setattr__(self, "entries_by_provider", derived_entries)
        elif self.entries_by_provider and not self.keys_by_provider:
            derived_keys: dict[str, list[str]] = {
                p: [e.api_key for e in entries]
                for p, entries in self.entries_by_provider.items()
            }
            object.__setattr__(self, "keys_by_provider", derived_keys)

    @classmethod
    def from_env(
        cls,
        env: dict[str, str] | None = None,
        toml_data: dict | None = None,
    ) -> "KeyRing":
        toml = toml_data if toml_data is not None else load_toml_data()
        source_env = env if env is not None else dict(os.environ)

        entries_by_provider: dict[str, list[KeyEntry]] = {}
        for provider, prefix in ENV_PREFIX.items():
            toml_raw = extract_provider_key_entries(toml, provider)
            toml_entries: list[KeyEntry] = []
            for raw in toml_raw:
                built = build_key_entry(raw)
                if built is not None:
                    toml_entries.append(built)
            seen_keys = {e.api_key for e in toml_entries}

            env_keys = collect_keys_with_prefix(prefix, env=source_env)
            extra = [KeyEntry(api_key=k) for k in env_keys if k and k not in seen_keys]
            merged = toml_entries + extra
            if merged:
                entries_by_provider[provider] = merged

        cf_account = (
            source_env.get("CLOUDFLARE_ACCOUNT_ID")
            or extract_provider_field(toml, "cloudflare_wai", "account_id")
        )
        if cf_account and not os.getenv("CLOUDFLARE_ACCOUNT_ID"):
            os.environ["CLOUDFLARE_ACCOUNT_ID"] = cf_account

        ollama_url = (
            source_env.get("OLLAMA_BACKEND_URL")
            or extract_provider_field(toml, "ollama_backend", "base_url")
        )
        if ollama_url:
            if not os.getenv("OLLAMA_BACKEND_URL"):
                os.environ["OLLAMA_BACKEND_URL"] = ollama_url
            entries_by_provider.setdefault("ollama_backend", [KeyEntry(api_key="")])

        return cls(entries_by_provider=entries_by_provider)

    def get(self, provider: str) -> list[str]:
        return [e.api_key for e in self.entries_by_provider.get(provider, [])]

    def get_entries(self, provider: str) -> list[KeyEntry]:
        return list(self.entries_by_provider.get(provider, []))

    def find_entry(self, provider: str, api_key: str) -> KeyEntry | None:
        for entry in self.entries_by_provider.get(provider, []):
            if entry.api_key == api_key:
                return entry
        return None

    def providers_with_keys(self) -> list[str]:
        return sorted(self.entries_by_provider.keys())

    def total_key_count(self) -> int:
        return sum(len(v) for v in self.entries_by_provider.values())


def mask_key(key: str) -> str:
    """Return last 4 chars only — never log full keys."""
    if not key:
        return "<empty>"
    if len(key) <= 4:
        return "…" + key
    return "…" + key[-4:]
