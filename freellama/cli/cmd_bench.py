#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""freellama bench — measure p50/p95/tok-s per provider."""

import argparse
import asyncio
import statistics
import time

import httpx
from rich.console import Console
from rich.table import Table

# Local imports
from freellama.config import load_config
from freellama.core.keys import KeyRing
from freellama.core.types import ChatMessage, ChatRequest
from freellama.providers.registry import build_providers, refresh_all_catalogs


def add_parser(sub: argparse._SubParsersAction) -> None:
    parser = sub.add_parser("bench", help="Benchmark p50/p95 latency per provider")
    parser.add_argument("--provider", default=None)
    parser.add_argument("--runs", type=int, default=3)
    parser.set_defaults(handler=handle)


def handle(args: argparse.Namespace) -> None:
    asyncio.run(run(args))


async def run(args: argparse.Namespace) -> None:
    config = load_config()
    key_ring = KeyRing.from_env()

    console = Console()
    table = Table(title="bench")
    table.add_column("provider")
    table.add_column("model")
    table.add_column("p50 s", justify="right")
    table.add_column("p95 s", justify="right")
    table.add_column("tok/s", justify="right")

    async with httpx.AsyncClient(timeout=config.request_timeout) as http:
        providers = build_providers(http)
        await refresh_all_catalogs(providers, key_ring)
        for name, provider in providers.items():
            if args.provider and name != args.provider:
                continue
            keys = key_ring.get(name)
            if not keys:
                continue
            models = provider.list_models()
            if not models:
                continue
            target = models[0]
            model_id = target.get("id", "")
            if not model_id:
                continue
            latencies, tokens = await bench_one(provider, keys[0], model_id, args.runs)
            if not latencies:
                continue
            p50 = round(statistics.median(latencies), 3)
            p95 = round(statistics.quantiles(latencies, n=20)[-1], 3) if len(latencies) > 1 else round(latencies[0], 3)
            tok_s = round(sum(tokens) / max(sum(latencies), 0.001), 1)
            table.add_row(name, model_id, str(p50), str(p95), str(tok_s))
    console.print(table)


async def bench_one(provider, key, model_id, runs):
    latencies: list[float] = []
    tokens: list[int] = []
    for _ in range(runs):
        request = ChatRequest(
            model=model_id,
            messages=[ChatMessage(role="user", content="Reply with exactly one short sentence.")],
            max_tokens=64,
            stream=False,
        )
        start = time.monotonic()
        text = ""
        try:
            async for chunk in provider.stream_chat(request, key, model_id):
                text += chunk.delta_text
        except Exception:
            continue
        latencies.append(time.monotonic() - start)
        tokens.append(max(1, len(text.split())))
    return latencies, tokens
