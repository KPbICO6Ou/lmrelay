#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Anthropic /v1/messages route."""

import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, StreamingResponse

# Local imports
from freellama.core.router import dispatch_chat
from freellama.translators.anthropic_to_canonical import translate_chat_request
from freellama.translators.canonical_to_anthropic import (
    aggregate_messages_response,
    format_messages_stream,
)

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/messages")
async def messages(request: Request):
    body = await request.json()
    canonical = translate_chat_request(body)
    state = request.app.state
    chunks = dispatch_chat(
        canonical, state.providers, state.key_ring, state.cooldown, state.health,
    )
    if canonical.stream:
        return StreamingResponse(
            format_messages_stream(chunks, model=canonical.model),
            media_type="text/event-stream",
        )
    payload = await aggregate_messages_response(chunks, model=canonical.model)
    return JSONResponse(payload)
