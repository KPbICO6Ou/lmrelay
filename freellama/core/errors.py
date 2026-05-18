#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Canonical error taxonomy. Every provider classifies its failures into these."""

from dataclasses import dataclass
from enum import Enum


class ErrorClass(str, Enum):
    AUTH            = "auth"             # 401 — drop key for this process lifetime
    RATE_LIMIT      = "rate_limit"       # 429 — cooldown N seconds
    QUOTA_EXHAUSTED = "quota_exhausted"  # daily/monthly limit — long cooldown
    MODEL_NOT_FOUND = "model_not_found"  # try next provider — no cooldown
    UPSTREAM_5XX    = "upstream_5xx"     # try next pair after short cooldown
    TIMEOUT         = "timeout"          # try next pair after short cooldown
    TRANSPORT       = "transport"        # network/DNS error
    UNKNOWN         = "unknown"          # log + try next pair


@dataclass
class CanonicalError(Exception):
    error_class: ErrorClass
    http_status: int | None
    message: str

    def __str__(self) -> str:
        return f"{self.error_class.value} (HTTP {self.http_status}): {self.message}"
