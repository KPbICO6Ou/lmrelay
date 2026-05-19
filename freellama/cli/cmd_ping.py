#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""freellama ping — list providers with on/off status, optionally probe each one.

For every provider freellama knows about, the table shows whether it has a
key, whether it is explicitly disabled via FREELLAMA_DISABLED_PROVIDERS,
and (unless --no-probe) the result of a minimal `Reply with one word:
pong` request against the first model in the provider's catalog.

The probe budget is intentionally tiny — max_tokens=4 — so it costs
roughly one token of free quota per provider per run.
"""

import argparse
import asyncio
import json
import time

import httpx
from rich.console import Console
from rich.table import Table

# Local imports
from freellama.config import load_config
from freellama.core.keys import PROVIDER_NAMES, KeyRing, mask_key
from freellama.core.types import ChatMessage, ChatRequest
from freellama.providers.base import BaseProvider
from freellama.providers.registry import build_providers, refresh_all_catalogs

PING_PROMPT = "Reply with one word: pong"
PING_MAX_TOKENS = 4
PING_TIMEOUT_SECONDS = 20.0


def add_parser(sub: argparse._SubParsersAction) -> None:
    parser = sub.add_parser(
        "ping",
        help="List providers (on/off) and probe each with a tiny ping-pong request",
    )
    parser.add_argument("--provider", default=None, help="probe only this provider")
    parser.add_argument("--no-probe", action="store_true",
                        help="just list providers and on/off status, do not send any request")
    parser.add_argument("--json", action="store_true")
    parser.set_defaults(handler=handle)


def handle(args: argparse.Namespace) -> None:
    asyncio.run(run(args))


async def run(args: argparse.Namespace) -> None:
    config = load_config()
    key_ring = KeyRing.from_env()

    rows: list[dict] = []
    async with httpx.AsyncClient(timeout=config.request_timeout) as http:
        providers = build_providers(http)

        catalogs_needed = not args.no_probe and any(
            should_probe(name, args.provider, key_ring, config.disabled_providers)
            for name in providers
        )
        if catalogs_needed:
            await refresh_all_catalogs(providers, key_ring)

        for name in PROVIDER_NAMES:
            row = inspect_provider(
                name=name,
                providers=providers,
                key_ring=key_ring,
                disabled=config.disabled_providers,
            )
            if args.provider and name != args.provider:
                row["probe_result"] = "skipped"
                row["probe_detail"] = "filtered by --provider"
                row["probe_ms"] = None
                rows.append(row)
                continue
            if args.no_probe or not row["enabled"]:
                row["probe_result"] = "skipped"
                row["probe_detail"] = row.get("status_reason", "")
                row["probe_ms"] = None
                rows.append(row)
                continue
            probe = await probe_provider(providers[name], key_ring.get(name)[0])
            row.update(probe)
            rows.append(row)

    if args.json:
        print(json.dumps(rows, indent=2))
        return

    render_table(rows)


def should_probe(
    name: str,
    only: str | None,
    key_ring: KeyRing,
    disabled: frozenset[str],
) -> bool:
    if only is not None and name != only:
        return False
    if name in disabled:
        return False
    return bool(key_ring.get(name))


def inspect_provider(
    name: str,
    providers: dict[str, BaseProvider],
    key_ring: KeyRing,
    disabled: frozenset[str],
) -> dict:
    keys = key_ring.get(name)
    has_key = bool(keys)
    is_disabled = name in disabled
    enabled = has_key and not is_disabled
    if is_disabled:
        reason = "disabled via FREELLAMA_DISABLED_PROVIDERS"
    elif not has_key:
        reason = "no key configured"
    else:
        reason = ""
    return {
        "provider":      name,
        "has_key":       has_key,
        "key_count":     len(keys),
        "first_key":     mask_key(keys[0]) if keys else None,
        "disabled":      is_disabled,
        "enabled":       enabled,
        "status_reason": reason,
    }


async def probe_provider(provider: BaseProvider, api_key: str) -> dict:
    """Send a minimal chat request. Return ok / fail + latency."""
    models = provider.list_models()
    if not models:
        return {
            "probe_result": "fail",
            "probe_detail": "no models in catalog (refresh failed or empty free tier)",
            "probe_ms":     None,
            "probe_model":  None,
        }
    model_id = next((m.get("id") for m in models if m.get("id")), None)
    if not model_id:
        return {
            "probe_result": "fail",
            "probe_detail": "catalog yielded no model id",
            "probe_ms":     None,
            "probe_model":  None,
        }
    request = ChatRequest(
        model=model_id,
        messages=[ChatMessage(role="user", content=PING_PROMPT)],
        max_tokens=PING_MAX_TOKENS,
        temperature=0.0,
        stream=False,
    )
    start = time.monotonic()
    text = ""
    try:
        coro = collect_first_chunk(provider, request, api_key, model_id)
        text = await asyncio.wait_for(coro, timeout=PING_TIMEOUT_SECONDS)
    except TimeoutError:
        return {
            "probe_result": "fail",
            "probe_detail": f"timeout after {PING_TIMEOUT_SECONDS:.0f}s",
            "probe_ms":     int((time.monotonic() - start) * 1000),
            "probe_model":  model_id,
        }
    except Exception as exc:
        return {
            "probe_result": "fail",
            "probe_detail": f"{type(exc).__name__}: {exc}"[:120],
            "probe_ms":     int((time.monotonic() - start) * 1000),
            "probe_model":  model_id,
        }
    elapsed_ms = int((time.monotonic() - start) * 1000)
    snippet = text.strip().replace("\n", " ")[:40]
    return {
        "probe_result": "ok",
        "probe_detail": snippet or "(empty body)",
        "probe_ms":     elapsed_ms,
        "probe_model":  model_id,
    }


async def collect_first_chunk(
    provider: BaseProvider,
    request: ChatRequest,
    api_key: str,
    model_id: str,
) -> str:
    text = ""
    async for chunk in provider.stream_chat(request, api_key, model_id):
        text += chunk.delta_text
        if chunk.finish_reason is not None:
            break
    return text


def render_table(rows: list[dict]) -> None:
    console = Console()
    table = Table(title="providers")
    table.add_column("provider")
    table.add_column("status")
    table.add_column("keys", justify="right")
    table.add_column("model")
    table.add_column("ping")
    table.add_column("ms", justify="right")
    table.add_column("detail")
    for r in rows:
        status = format_status(r)
        ping = format_ping(r.get("probe_result"))
        ms = "" if r.get("probe_ms") is None else str(r["probe_ms"])
        detail = r.get("probe_detail") or r.get("status_reason") or ""
        table.add_row(
            r["provider"],
            status,
            str(r["key_count"]),
            r.get("probe_model") or "-",
            ping,
            ms,
            detail[:60],
        )
    console.print(table)


def format_status(row: dict) -> str:
    if row["enabled"]:
        return "[green]enabled[/green]"
    if row["disabled"]:
        return "[red]disabled[/red]"
    return "[yellow]no key[/yellow]"


def format_ping(result: str | None) -> str:
    if result == "ok":
        return "[green]pong ✓[/green]"
    if result == "fail":
        return "[red]fail ✗[/red]"
    return "-"
