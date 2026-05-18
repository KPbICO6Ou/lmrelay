#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FastAPI error handlers — canonical -> wire-format error bodies."""

import logging
import traceback

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

# Local imports
from freellama.core.errors import CanonicalError, ErrorClass

logger = logging.getLogger(__name__)


HTTP_STATUS_FOR_CLASS = {
    ErrorClass.AUTH:            401,
    ErrorClass.RATE_LIMIT:      429,
    ErrorClass.QUOTA_EXHAUSTED: 429,
    ErrorClass.MODEL_NOT_FOUND: 404,
    ErrorClass.UPSTREAM_5XX:    502,
    ErrorClass.TIMEOUT:         504,
    ErrorClass.TRANSPORT:       502,
    ErrorClass.UNKNOWN:         500,
}


def register(app: FastAPI) -> None:
    @app.exception_handler(CanonicalError)
    async def handle_canonical(request: Request, exc: CanonicalError):
        status = HTTP_STATUS_FOR_CLASS.get(exc.error_class, 500)
        return JSONResponse(
            status_code=status,
            content={"error": {
                "type":    exc.error_class.value,
                "message": exc.message,
                "status":  exc.http_status,
            }},
        )

    @app.exception_handler(HTTPException)
    async def handle_http_exception(request: Request, exc: HTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"type": "http_error", "message": str(exc.detail)}},
        )

    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, exc: Exception):
        logger.error(
            f"unhandled: {type(exc).__name__}: {exc}\n{traceback.format_exc()}",
        )
        return JSONResponse(
            status_code=500,
            content={"error": {
                "type":    "internal_error",
                "message": f"{type(exc).__name__}: {exc}",
            }},
        )
