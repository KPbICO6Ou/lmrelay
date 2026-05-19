#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Persistent sliding-window success/fail tracker per (provider, key)."""

import json
import logging
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class HealthTracker:
    """Rolling success ratio per (provider, key). Persists to JSON."""

    window_size: int
    storage_path: Path
    samples: dict[tuple[str, str], deque] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path, window_size: int) -> "HealthTracker":
        tracker = cls(window_size=window_size, storage_path=path)
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                for composite_key, samples in data.items():
                    if "\x00" not in composite_key:
                        continue
                    provider, api_key = composite_key.split("\x00", 1)
                    tracker.samples[(provider, api_key)] = deque(
                        samples[-window_size:], maxlen=window_size,
                    )
            except (json.JSONDecodeError, ValueError, OSError) as exc:
                logger.warning(f"health: failed to load {path}: {type(exc).__name__}: {exc}")
        return tracker

    def record(self, provider: str, key: str, success: bool) -> None:
        bucket = self.samples.setdefault(
            (provider, key), deque(maxlen=self.window_size),
        )
        bucket.append(1 if success else 0)

    def score(self, provider: str, key: str) -> float:
        bucket = self.samples.get((provider, key))
        if not bucket:
            return 0.5
        return sum(bucket) / len(bucket)

    def sample_count(self, provider: str, key: str) -> int:
        return len(self.samples.get((provider, key), ()))

    def flush(self) -> None:
        serializable = {
            f"{p}\x00{k}": list(b) for (p, k), b in self.samples.items()
        }
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.storage_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(serializable), encoding="utf-8")
        tmp.replace(self.storage_path)
