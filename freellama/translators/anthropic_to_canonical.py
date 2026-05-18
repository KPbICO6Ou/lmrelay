#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Translate Anthropic /v1/messages bodies to canonical."""

from typing import Any

# Local imports
from freellama.core.types import ChatMessage, ChatRequest, ToolDef


def translate_content_blocks(content: Any) -> tuple[str, list[dict], str | None]:
    """Return (text, tool_calls, tool_result_for) extracted from Anthropic content.

    Anthropic content can be:
    - a string
    - a list of blocks: {"type": "text", "text": "..."},
      {"type": "tool_use", "id": "...", "name": "...", "input": {...}},
      {"type": "tool_result", "tool_use_id": "...", "content": "..."},
      {"type": "image", "source": {...}}
    """
    if isinstance(content, str):
        return content, [], None
    text_parts: list[str] = []
    tool_calls: list[dict] = []
    tool_result_for: str | None = None
    for block in content or []:
        if not isinstance(block, dict):
            continue
        btype = block.get("type")
        if btype == "text":
            text_parts.append(block.get("text", ""))
        elif btype == "tool_use":
            tool_calls.append({
                "id": block.get("id"),
                "type": "function",
                "function": {
                    "name": block.get("name", ""),
                    "arguments": _to_json_string(block.get("input", {})),
                },
            })
        elif btype == "tool_result":
            tool_result_for = block.get("tool_use_id")
            inner = block.get("content")
            if isinstance(inner, str):
                text_parts.append(inner)
            elif isinstance(inner, list):
                for sub in inner:
                    if isinstance(sub, dict) and sub.get("type") == "text":
                        text_parts.append(sub.get("text", ""))
    return "".join(text_parts), tool_calls, tool_result_for


def _to_json_string(value: Any) -> str:
    import json
    if isinstance(value, str):
        return value
    return json.dumps(value)


def translate_message(message: dict) -> ChatMessage:
    role = message.get("role", "user")
    text, tool_calls, tool_result_for = translate_content_blocks(message.get("content"))
    if tool_result_for is not None:
        return ChatMessage(role="tool", content=text, tool_call_id=tool_result_for)
    if role == "assistant" and tool_calls:
        return ChatMessage(role="assistant", content=text, tool_calls=tool_calls)
    return ChatMessage(role=role, content=text)


def translate_chat_request(body: dict[str, Any]) -> ChatRequest:
    """Anthropic /v1/messages body -> canonical ChatRequest.

    'system' is top-level in Anthropic; we prepend it as a system message.
    """
    messages: list[ChatMessage] = []
    system = body.get("system")
    if isinstance(system, str) and system:
        messages.append(ChatMessage(role="system", content=system))
    elif isinstance(system, list):
        parts = [b.get("text", "") for b in system if isinstance(b, dict) and b.get("type") == "text"]
        if parts:
            messages.append(ChatMessage(role="system", content="".join(parts)))

    for raw in body.get("messages", []):
        messages.append(translate_message(raw))

    tools_raw = body.get("tools") or []
    tools: list[ToolDef] = []
    for t in tools_raw:
        tools.append(ToolDef(function={
            "name":        t.get("name", ""),
            "description": t.get("description", ""),
            "parameters":  t.get("input_schema") or {"type": "object", "properties": {}},
        }))

    tool_choice_raw = body.get("tool_choice")
    tool_choice: str | dict | None = None
    if isinstance(tool_choice_raw, dict):
        tc_type = tool_choice_raw.get("type")
        if tc_type == "auto":
            tool_choice = "auto"
        elif tc_type == "any":
            tool_choice = "required"
        elif tc_type == "tool":
            tool_choice = {"type": "function", "function": {"name": tool_choice_raw.get("name", "")}}

    return ChatRequest(
        model=body["model"],
        messages=messages,
        tools=tools or None,
        tool_choice=tool_choice,
        stream=bool(body.get("stream", False)),
        temperature=body.get("temperature"),
        top_p=body.get("top_p"),
        max_tokens=body.get("max_tokens"),
        stop=body.get("stop_sequences"),
    )
