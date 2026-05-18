#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Request-id, access logging, and Bearer-token auth middleware."""

import logging
import time
import uuid

from fastapi import FastAPI, Request, Response

# Local imports
from freellama.core.auth import check_bearer_token

logger = logging.getLogger(__name__)

PUBLIC_PATHS = {
    "/health", "/ready", "/metrics", "/docs", "/openapi.json", "/redoc",
}


def register(app: FastAPI) -> None:
    @app.middleware("http")
    async def log_and_authenticate(request: Request, call_next):
        request_id = uuid.uuid4().hex[:12]
        request.state.request_id = request_id
        start = time.monotonic()

        config = request.app.state.config
        path = request.url.path
        if config.auth_token and path not in PUBLIC_PATHS:
            header = request.headers.get("authorization", "")
            if not check_bearer_token(header, config.auth_token):
                client = request.client.host if request.client else "-"
                logger.warning(f"{client} {request.method} {path}: 401 (auth)")
                return Response(status_code=401, content="Unauthorized")

        response: Response = await call_next(request)
        elapsed = time.monotonic() - start
        client = request.client.host if request.client else "-"
        logger.info(
            f"{client} {request.method} {path}: "
            f"{response.status_code} ({elapsed:.2f}s) [req={request_id}]"
        )
        response.headers["X-Freellama-Request-Id"] = request_id
        return response
