#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""freellama reload — tell a running gateway to re-read freellama.toml and .env."""

import argparse
import json
import sys

import httpx

# Local imports
from freellama.config import load_config


def add_parser(sub: argparse._SubParsersAction) -> None:
    parser = sub.add_parser(
        "reload",
        help="Tell a running freellama serve to re-read its config (toml + .env)",
    )
    parser.add_argument("--url", default=None,
                        help="base URL of a running gateway (default: http://127.0.0.1:<port>)")
    parser.add_argument("--json", action="store_true")
    parser.set_defaults(handler=handle)


def handle(args: argparse.Namespace) -> None:
    config = load_config()
    bind_host = "127.0.0.1" if config.host in ("0.0.0.0", "::") else config.host
    base_url = args.url or f"http://{bind_host}:{config.port}"

    headers = {"Content-Type": "application/json"}
    if config.auth_token:
        headers["Authorization"] = f"Bearer {config.auth_token}"

    try:
        response = httpx.post(f"{base_url}/admin/reload", headers=headers, timeout=10)
    except httpx.ConnectError:
        print(f"could not reach freellama at {base_url}: is the gateway running?")
        sys.exit(2)
    except httpx.RequestError as exc:
        print(f"transport error: {type(exc).__name__}: {exc}")
        sys.exit(2)

    if response.status_code == 401:
        print("reload rejected: invalid or missing auth token")
        sys.exit(3)
    if response.status_code >= 400:
        print(f"reload failed: HTTP {response.status_code} {response.text[:200]}")
        sys.exit(1)

    payload = response.json()
    if args.json:
        print(json.dumps(payload, indent=2))
        return

    print("reload: ok")
    print(f"  toml:              {payload.get('toml_path') or '(none — using env vars only)'}")
    print(f"  providers active:  {', '.join(payload.get('providers') or [])}")
    if payload.get("disabled_providers"):
        print(f"  providers disabled: {', '.join(payload['disabled_providers'])}")
    print(f"  total keys:        {payload.get('total_keys', 0)}")
