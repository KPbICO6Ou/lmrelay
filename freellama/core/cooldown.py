#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""In-memory cooldown matrix per (provider, key) keyed by error class."""

import time
from dataclasses import dataclass, field

# Local imports
from freellama.core.errors import ErrorClass

COOLDOWN_TTL: dict[ErrorClass, int] = {
    ErrorClass.RATE_LIMIT:      60,
    ErrorClass.QUOTA_EXHAUSTED: 3600,
    ErrorClass.UPSTREAM_5XX:    30,
    ErrorClass.TIMEOUT:         30,
    ErrorClass.TRANSPORT:       30,
    ErrorClass.AUTH:            10 ** 12,
    ErrorClass.MODEL_NOT_FOUND: 0,
    ErrorClass.UNKNOWN:         30,
}


@dataclass
class CooldownMatrix:
    """Map (provider, key) -> expires_at_monotonic. Stateless across restarts."""

    expirations: dict[tuple[str, str], float] = field(default_factory=dict)

    def mark(self, provider: str, key: str, error: ErrorClass) -> None:
        ttl = COOLDOWN_TTL.get(error, 0)
        if ttl <= 0:
            return
        self.expirations[(provider, key)] = time.monotonic() + ttl

    def is_cooling(self, provider: str, key: str) -> bool:
        expires = self.expirations.get((provider, key))
        if expires is None:
            return False
        if time.monotonic() > expires:
            self.expirations.pop((provider, key), None)
            return False
        return True

    def cooling_pairs(self) -> list[tuple[str, str, float]]:
        """Return active cooling pairs with seconds remaining."""
        now = time.monotonic()
        return [(p, k, exp - now) for (p, k), exp in self.expirations.items() if exp > now]

    def clear(self, provider: str | None = None, key: str | None = None) -> None:
        if provider is None and key is None:
            self.expirations.clear()
            return
        for pair in list(self.expirations.keys()):
            if provider is not None and pair[0] != provider:
                continue
            if key is not None and pair[1] != key:
                continue
            self.expirations.pop(pair, None)
