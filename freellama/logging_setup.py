#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Centralized logging configuration. Called once at startup."""

import logging

LOG_FORMAT  = "%(asctime)s.%(msecs)03d [%(levelname)s]: (%(name)s) %(message)s"
LOG_DATEFMT = "%Y-%m-%d %H:%M:%S"


def setup_logging(level: str = "INFO") -> None:
    """Initialize logging once. Safe to call multiple times (uses force=True)."""
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    logging.basicConfig(
        handlers=[logging.StreamHandler()],
        format=LOG_FORMAT,
        datefmt=LOG_DATEFMT,
        level=numeric_level,
        force=True,
    )
    for noisy in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logger = logging.getLogger(noisy)
        logger.handlers = []
        logger.propagate = True
