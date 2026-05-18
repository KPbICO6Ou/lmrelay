#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Materialized index over provider catalogs. Cached per fingerprint.

Hot path (resolve_model_name, alias resolution, /v1/models, /api/tags)
used to scan providers x list_models() per request. With ~7 providers
and a few hundred OpenRouter free models, that is O(P*M) every chat
request plus a fresh list copy per call. This module exposes one
materialized view: provider -> {model_id: meta}, plus an inverted
index by model_id and by slash-suffix, with a small in-memory cache
invalidated when any provider's `catalog` attribute is re-assigned
(which happens inside refresh_catalog).
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from freellama.providers.base import BaseProvider


@dataclass(frozen=True)
class CatalogIndex:
    """Read-only materialized view. Identity-stable across cache hits."""

    by_provider: dict[str, dict[str, dict]]
    by_provider_lower: dict[str, list[tuple[str, str]]]
    by_id: dict[str, list[tuple[str, str]]]
    by_slash_tail: dict[str, list[tuple[str, str]]]
    items: list[tuple[str, str, dict]]


_cache_providers_id: int = 0
_cache_fingerprint: tuple = ()
_cache_index: CatalogIndex | None = None


def _fingerprint(providers: "dict[str, BaseProvider]") -> tuple:
    """Cheap identity of the current catalogs.

    `self.catalog` in every provider is re-assigned by refresh_catalog,
    so id() of that list changes exactly when the catalog changes.
    Fallback to id(provider) keeps tests with FakeProvider stable.
    """
    return tuple(
        (name, id(getattr(p, "catalog", p)))
        for name, p in providers.items()
    )


def get_catalog_index(providers: "dict[str, BaseProvider]") -> CatalogIndex:
    """Return cached index. Rebuilds only when any catalog was re-assigned."""
    global _cache_providers_id, _cache_fingerprint, _cache_index
    pid = id(providers)
    fp = _fingerprint(providers)
    if (
        _cache_index is not None
        and _cache_providers_id == pid
        and _cache_fingerprint == fp
    ):
        return _cache_index
    _cache_index = _build_index(providers)
    _cache_providers_id = pid
    _cache_fingerprint = fp
    return _cache_index


def invalidate_catalog_index() -> None:
    """Force rebuild on next get_catalog_index call. Used by tests."""
    global _cache_index
    _cache_index = None


def _build_index(providers: "dict[str, BaseProvider]") -> CatalogIndex:
    by_provider: dict[str, dict[str, dict]] = {}
    by_provider_lower: dict[str, list[tuple[str, str]]] = {}
    by_id: dict[str, list[tuple[str, str]]] = {}
    by_slash_tail: dict[str, list[tuple[str, str]]] = {}
    items: list[tuple[str, str, dict]] = []
    for prov_name, provider in providers.items():
        prov_models: dict[str, dict] = {}
        prov_lower: list[tuple[str, str]] = []
        for m in provider.list_models():
            mid = m.get("id", "")
            if not mid:
                continue
            prov_models[mid] = m
            prov_lower.append((mid, mid.lower()))
            items.append((prov_name, mid, m))
            by_id.setdefault(mid, []).append((prov_name, mid))
            if "/" in mid:
                parts = mid.split("/")
                for i in range(1, len(parts)):
                    suffix = "/".join(parts[i:])
                    by_slash_tail.setdefault(suffix, []).append((prov_name, mid))
        by_provider[prov_name] = prov_models
        by_provider_lower[prov_name] = prov_lower
    return CatalogIndex(
        by_provider=by_provider,
        by_provider_lower=by_provider_lower,
        by_id=by_id,
        by_slash_tail=by_slash_tail,
        items=items,
    )
