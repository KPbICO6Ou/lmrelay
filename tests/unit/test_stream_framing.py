#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""NDJSON / SSE framing helpers."""

import json

from freellama.translators.stream_framing import (
    ndjson_chunk,
    parse_sse_data_line,
    sse_done,
    sse_event,
)


def test_ndjson_one_line_one_record():
    blob = ndjson_chunk({"a": 1, "b": "x"})
    assert blob.endswith(b"\n")
    decoded = json.loads(blob.rstrip(b"\n"))
    assert decoded == {"a": 1, "b": "x"}


def test_sse_event_data_only():
    blob = sse_event(None, {"k": 1})
    assert blob == b'data: {"k": 1}\n\n'


def test_sse_event_named():
    blob = sse_event("message_start", {"x": 2})
    assert blob.startswith(b"event: message_start\ndata: ")
    assert blob.endswith(b"\n\n")


def test_sse_done():
    assert sse_done() == b"data: [DONE]\n\n"


def test_parse_sse_data_line_handles_done():
    assert parse_sse_data_line("data: [DONE]") is None
    assert parse_sse_data_line("") is None
    assert parse_sse_data_line(": comment") is None


def test_parse_sse_data_line_decodes_json():
    assert parse_sse_data_line('data: {"k": 1}') == {"k": 1}


def test_parse_sse_data_line_invalid_json_returns_none():
    assert parse_sse_data_line("data: not-json") is None
