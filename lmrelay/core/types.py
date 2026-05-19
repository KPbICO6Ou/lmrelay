#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Canonical request/response models. All wire formats translate to/from these."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ChatMessage(BaseModel):
    """One conversational turn in canonical form."""

    model_config = ConfigDict(extra="allow")

    role: Literal["system", "user", "assistant", "tool"]
    content: str | list[dict] | None = ""
    name: str | None = None
    tool_calls: list[dict] | None = None
    tool_call_id: str | None = None


class ToolDef(BaseModel):
    """Function/tool definition in OpenAI-shape (the de-facto industry standard)."""

    type: Literal["function"] = "function"
    function: dict[str, Any]


class ChatRequest(BaseModel):
    """Canonical chat request. Every wire protocol translates inbound to this."""

    model: str
    messages: list[ChatMessage]
    tools: list[ToolDef] | None = None
    tool_choice: str | dict | None = None
    stream: bool = False
    temperature: float | None = None
    top_p: float | None = None
    max_tokens: int | None = None
    stop: list[str] | None = None
    seed: int | None = None
    response_format: dict | None = None


class ChatResponseChunk(BaseModel):
    """One streaming chunk. Non-streaming responses arrive as a single chunk."""

    request_id: str = ""
    model: str = ""
    role: Literal["assistant"] = "assistant"
    delta_text: str = ""
    delta_tool_calls: list[dict] = Field(default_factory=list)
    finish_reason: Literal["stop", "length", "tool_calls", "content_filter"] | None = None
    usage: dict | None = None


class EmbeddingRequest(BaseModel):
    model: str
    input: str | list[str]


class EmbeddingResponse(BaseModel):
    model: str
    embeddings: list[list[float]]
    usage: dict | None = None
