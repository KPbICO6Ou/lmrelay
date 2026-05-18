#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""freellama list — show available models per provider (uses cached catalog)."""

import argparse
import asyncio
import json

import httpx
from rich.console import Console
from rich.table import Table

# Local imports
from freellama.config import load_config
from freellama.core.aliases import ALIASES
from freellama.core.keys import KeyRing
from freellama.core.model_catalog import ModelCatalog
from freellama.core.paths import CATALOG_PATH
from freellama.providers.registry import build_providers, refresh_all_catalogs


def add_parser(sub: argparse._SubParsersAction) -> None:
    parser = sub.add_parser("list", help="List available models")
    parser.add_argument("--provider", default=None)
    parser.add_argument("--alias", default=None)
    parser.add_argument("--refresh", action="store_true", help="force a live catalog refresh")
    parser.add_argument("--json", action="store_true")
    parser.set_defaults(handler=handle)


def handle(args: argparse.Namespace) -> None:
    asyncio.run(run(args))


async def run(args: argparse.Namespace) -> None:
    config = load_config()
    catalog = ModelCatalog.load(CATALOG_PATH, config.model_catalog_ttl)
    key_ring = KeyRing.from_env()

    if args.refresh or not catalog.is_fresh():
        async with httpx.AsyncClient(timeout=config.request_timeout) as http:
            providers = build_providers(http)
            await refresh_all_catalogs(providers, key_ring)
            for name, provider in providers.items():
                catalog.set_provider_models(name, provider.list_models())
        catalog.flush()

    data = catalog.all_provider_models()

    if args.alias:
        alias = ALIASES.get(args.alias)
        if not alias:
            print(f"Unknown alias '{args.alias}'. Known: {', '.join(ALIASES)}")
            return
        matched: list[tuple[str, str]] = []
        for provider_name in alias.prefer_providers:
            for m in data.get(provider_name, []):
                mid = m.get("id", "")
                if not mid:
                    continue
                if alias.keyword_filter and not any(kw in mid.lower() for kw in alias.keyword_filter):
                    continue
                matched.append((provider_name, mid))
        emit(matched, args.json, title=f"alias {args.alias}")
        return

    if args.provider:
        items = [(args.provider, m.get("id", "")) for m in data.get(args.provider, []) if m.get("id")]
        emit(items, args.json, title=args.provider)
        return

    all_items: list[tuple[str, str]] = []
    for provider_name, models in data.items():
        for m in models:
            if m.get("id"):
                all_items.append((provider_name, m["id"]))
    emit(all_items, args.json, title="all providers")


def emit(items: list[tuple[str, str]], as_json: bool, title: str) -> None:
    if as_json:
        print(json.dumps([{"provider": p, "model": m} for p, m in items], indent=2))
        return
    console = Console()
    table = Table(title=title)
    table.add_column("provider")
    table.add_column("model")
    for provider, model in items:
        table.add_row(provider, model)
    if not items:
        console.print("[yellow]No models found. Run `freellama list --refresh`.[/yellow]")
    else:
        console.print(table)
