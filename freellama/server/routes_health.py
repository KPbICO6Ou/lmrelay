#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Health/readiness/metrics endpoints (no auth)."""

from fastapi import APIRouter, Request, Response

# Local imports
from freellama import __version__

router = APIRouter()


@router.get("/health")
async def health() -> dict:
    return {"status": "ok", "version": __version__}


@router.get("/ready")
async def ready(request: Request) -> dict:
    """Ready when at least one provider has a key."""
    key_ring = request.app.state.key_ring
    providers = key_ring.providers_with_keys()
    if not providers:
        return {"ready": False, "reason": "no provider keys configured"}
    return {"ready": True, "providers": providers}


@router.get("/metrics")
async def metrics(request: Request) -> Response:
    """Minimal Prometheus text exposition. Disabled unless FREELLAMA_METRICS=on."""
    config = request.app.state.config
    if not config.metrics_enabled:
        return Response(status_code=404, content="metrics disabled")
    health_tracker = request.app.state.health
    cooldown = request.app.state.cooldown
    lines = [
        "# HELP freellama_cooling_pairs Active cooling (provider, key) pairs",
        "# TYPE freellama_cooling_pairs gauge",
        f"freellama_cooling_pairs {len(cooldown.cooling_pairs())}",
        "# HELP freellama_health_score Rolling-window success ratio per (provider, key)",
        "# TYPE freellama_health_score gauge",
    ]
    for (provider, key), samples in health_tracker.samples.items():
        if not samples:
            continue
        score = sum(samples) / len(samples)
        masked = (key[-4:] if key else "_")
        lines.append(f'freellama_health_score{{provider="{provider}",key="{masked}"}} {score:.4f}')
    return Response(content="\n".join(lines) + "\n", media_type="text/plain; version=0.0.4")
