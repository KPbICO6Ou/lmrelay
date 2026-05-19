#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Cached per-provider model catalog, persisted to disk with TTL."""

import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class ModelCatalog:
    """Persistent catalog: provider -> list of model dicts. Refreshed on TTL expiry."""

    storage_path: Path
    ttl_seconds: int
    data: dict[str, list[dict]] = field(default_factory=dict)
    refreshed_at: float = 0.0

    @classmethod
    def load(cls, path: Path, ttl_seconds: int) -> "ModelCatalog":
        catalog = cls(storage_path=path, ttl_seconds=ttl_seconds)
        if path.exists():
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
                catalog.data = payload.get("data", {})
                catalog.refreshed_at = float(payload.get("refreshed_at", 0.0))
            except (json.JSONDecodeError, OSError, ValueError) as exc:
                logger.warning(f"catalog: failed to load {path}: {type(exc).__name__}: {exc}")
        return catalog

    def is_fresh(self) -> bool:
        if self.refreshed_at <= 0:
            return False
        return (time.time() - self.refreshed_at) < self.ttl_seconds

    def set_provider_models(self, provider: str, models: list[dict]) -> None:
        self.data[provider] = list(models)

    def get_provider_models(self, provider: str) -> list[dict]:
        return list(self.data.get(provider, []))

    def all_provider_models(self) -> dict[str, list[dict]]:
        return {k: list(v) for k, v in self.data.items()}

    def flush(self) -> None:
        self.refreshed_at = time.time()
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.storage_path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps({"refreshed_at": self.refreshed_at, "data": self.data}),
            encoding="utf-8",
        )
        tmp.replace(self.storage_path)
