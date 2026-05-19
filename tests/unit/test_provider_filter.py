#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ProviderFilter rules + per-provider TOML wiring."""

import textwrap
from pathlib import Path

import httpx

from freellama.core.provider_filter import ProviderFilter, build_provider_filter
from freellama.providers.openrouter import OpenRouterProvider, classify_tier
from freellama.providers.registry import build_providers, load_provider_filters


def write(path: Path, text: str) -> None:
    path.write_text(textwrap.dedent(text), encoding="utf-8")


def test_default_filter_is_free_only():
    f = ProviderFilter()
    assert f.allows({"id": "free-model", "tier": "free"})
    assert not f.allows({"id": "paid-model", "tier": "paid"})


def test_include_paid_opens_paid_lane():
    f = ProviderFilter(include_paid=True)
    assert f.allows({"id": "x", "tier": "free"})
    assert f.allows({"id": "x", "tier": "paid"})


def test_include_free_false_drops_free():
    f = ProviderFilter(include_free=False, include_paid=True)
    assert not f.allows({"id": "x", "tier": "free"})
    assert f.allows({"id": "x", "tier": "paid"})


def test_exclude_wins_over_include():
    f = ProviderFilter(
        include_paid=True,
        exclude=("meta-llama/*",),
    )
    assert not f.allows({"id": "meta-llama/llama-3-70b", "tier": "paid"})
    assert not f.allows({"id": "meta-llama/llama-3-70b:free", "tier": "free"})
    assert f.allows({"id": "qwen/qwen3", "tier": "paid"})


def test_include_extra_overrides_paid_default():
    """Default has include_paid=False, but extra glob brings a paid model in."""
    f = ProviderFilter(include_extra=("openai/gpt-4o-mini",))
    assert f.allows({"id": "openai/gpt-4o-mini", "tier": "paid"})
    assert not f.allows({"id": "openai/gpt-4o", "tier": "paid"})


def test_exclude_beats_include_extra():
    f = ProviderFilter(
        include_extra=("openai/*",),
        exclude=("openai/gpt-4o",),
    )
    assert f.allows({"id": "openai/gpt-4o-mini", "tier": "paid"})
    assert not f.allows({"id": "openai/gpt-4o", "tier": "paid"})


def test_missing_tier_defaults_to_free():
    """Providers that don't tag their models still pass include_free=True."""
    f = ProviderFilter()
    assert f.allows({"id": "untagged"})


def test_unknown_tier_is_dropped():
    f = ProviderFilter(include_paid=True)
    assert not f.allows({"id": "x", "tier": "experimental"})


def test_empty_id_is_dropped():
    f = ProviderFilter(include_paid=True)
    assert not f.allows({"tier": "free"})
    assert not f.allows({"id": "", "tier": "free"})


def test_build_provider_filter_reads_all_fields():
    section = {
        "include_free":  False,
        "include_paid":  True,
        "include_extra": ["openai/gpt-4o-mini", "anthropic/*"],
        "exclude":       ["meta-llama/llama-3.2-1b:free"],
    }
    f = build_provider_filter(section)
    assert f.include_free is False
    assert f.include_paid is True
    assert "openai/gpt-4o-mini" in f.include_extra
    assert "anthropic/*" in f.include_extra
    assert f.exclude == ("meta-llama/llama-3.2-1b:free",)


def test_build_provider_filter_defaults_when_section_empty():
    f = build_provider_filter({})
    assert f.include_free is True
    assert f.include_paid is False
    assert f.include_extra == ()
    assert f.exclude == ()


def test_openrouter_classify_tier():
    assert classify_tier({"id": "qwen/qwen3-coder:free"}) == "free"
    assert classify_tier({"id": "qwen/qwen3-coder", "pricing": {"prompt": "0"}}) == "free"
    assert classify_tier({"id": "openai/gpt-4o", "pricing": {"prompt": "0.0000025"}}) == "paid"
    # Missing pricing AND no :free → paid (defensive)
    assert classify_tier({"id": "weird-no-meta"}) == "paid"


def test_base_provider_filter_applied_in_list_models():
    """BaseProvider.list_models filters self.catalog through self.filter."""
    provider = OpenRouterProvider(http=httpx.AsyncClient())
    provider.catalog = [
        {"id": "qwen/qwen3-coder:free", "tier": "free"},
        {"id": "openai/gpt-4o-mini",    "tier": "paid"},
        {"id": "openai/gpt-4o",         "tier": "paid"},
    ]

    provider.set_filter(ProviderFilter())                       # default — free only
    ids = [m["id"] for m in provider.list_models()]
    assert ids == ["qwen/qwen3-coder:free"]

    provider.set_filter(ProviderFilter(include_paid=True))      # everything
    ids = [m["id"] for m in provider.list_models()]
    assert set(ids) == {"qwen/qwen3-coder:free", "openai/gpt-4o-mini", "openai/gpt-4o"}

    provider.set_filter(ProviderFilter(
        include_extra=("openai/gpt-4o-mini",),                  # cherry-pick paid
    ))
    ids = [m["id"] for m in provider.list_models()]
    assert set(ids) == {"qwen/qwen3-coder:free", "openai/gpt-4o-mini"}

    # list_all_models bypasses the filter
    assert len(provider.list_all_models()) == 3


def test_load_provider_filters_reads_toml(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FREELLAMA_HOME", str(tmp_path / "home"))
    write(tmp_path / "freellama.toml", """
        [provider.openrouter]
        include_paid  = true
        include_extra = ["anthropic/*"]
        exclude       = ["openai/o1-*"]

        [provider.groq]
        # All defaults
    """)
    filters = load_provider_filters()
    or_f = filters["openrouter"]
    assert or_f.include_paid is True
    assert or_f.include_extra == ("anthropic/*",)
    assert or_f.exclude == ("openai/o1-*",)

    groq_f = filters["groq"]
    assert groq_f.include_free is True
    assert groq_f.include_paid is False


def test_build_providers_applies_filters_from_toml(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FREELLAMA_HOME", str(tmp_path / "home"))
    write(tmp_path / "freellama.toml", """
        [provider.openrouter]
        include_paid = true
    """)
    http = httpx.AsyncClient()
    providers = build_providers(http)
    assert providers["openrouter"].filter.include_paid is True
    assert providers["groq"].filter.include_paid is False


def test_base_provider_init_seeds_default_filter():
    provider = OpenRouterProvider(http=httpx.AsyncClient())
    assert isinstance(provider.filter, ProviderFilter)
    assert provider.filter.include_free is True
    assert provider.filter.include_paid is False
