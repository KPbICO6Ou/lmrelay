#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""freellama audit-models — live-probe each model with each key."""

import argparse
import asyncio
import json

import httpx
from rich.console import Console
from rich.table import Table

# Local imports
from freellama.config import load_config
from freellama.core.health import HealthTracker
from freellama.core.keys import KeyRing, mask_key
from freellama.core.model_catalog import ModelCatalog
from freellama.core.paths import CATALOG_PATH, HEALTH_PATH
from freellama.core.types import ChatMessage, ChatRequest
from freellama.providers.registry import build_providers, refresh_all_catalogs


def add_parser(sub: argparse._SubParsersAction) -> None:
    parser = sub.add_parser("audit-models", help="Probe each model with each key")
    parser.add_argument("--provider", default=None)
    parser.add_argument("--limit", type=int, default=10, help="max models per provider")
    parser.add_argument("--json", action="store_true")
    parser.set_defaults(handler=handle)


def handle(args: argparse.Namespace) -> None:
    asyncio.run(run(args))


async def run(args: argparse.Namespace) -> None:
    config = load_config()
    key_ring = KeyRing.from_env()
    health = HealthTracker.load(HEALTH_PATH, config.health_window)
    catalog = ModelCatalog.load(CATALOG_PATH, config.model_catalog_ttl)

    results: list[dict] = []
    async with httpx.AsyncClient(timeout=config.request_timeout) as http:
        providers = build_providers(http)
        await refresh_all_catalogs(providers, key_ring)
        for name, provider in providers.items():
            if args.provider and name != args.provider:
                continue
            for key in key_ring.get(name):
                models = provider.list_models()[:args.limit]
                for m in models:
                    mid = m.get("id", "")
                    if not mid:
                        continue
                    outcome = await probe_one(provider, key, mid)
                    results.append({
                        "provider": name,
                        "key":      mask_key(key),
                        "model":    mid,
                        **outcome,
                    })
                    health.record(name, key, outcome["ok"])
            catalog.set_provider_models(name, provider.list_models())

    health.flush()
    catalog.flush()

    if args.json:
        print(json.dumps(results, indent=2))
        return

    console = Console()
    table = Table(title="audit-models")
    table.add_column("provider")
    table.add_column("key")
    table.add_column("model")
    table.add_column("ok")
    table.add_column("detail")
    for r in results:
        table.add_row(r["provider"], r["key"], r["model"],
                      "✓" if r["ok"] else "✗", r["detail"])
    console.print(table)


async def probe_one(provider, key, model_id) -> dict:
    request = ChatRequest(
        model=model_id,
        messages=[ChatMessage(role="user", content="ping")],
        max_tokens=1,
        stream=False,
    )
    try:
        async for _ in provider.stream_chat(request, key, model_id):
            return {"ok": True, "detail": "ok"}
        return {"ok": True, "detail": "ok"}
    except Exception as exc:
        return {"ok": False, "detail": f"{type(exc).__name__}: {exc}"[:80]}
