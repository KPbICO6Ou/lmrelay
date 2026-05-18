#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Bearer-token authentication helpers."""

import hmac


def check_bearer_token(authorization_header: str, expected_token: str) -> bool:
    """Constant-time compare of `Authorization: Bearer <token>` against expected_token."""
    if not authorization_header or not expected_token:
        return False
    parts = authorization_header.split(None, 1)
    if len(parts) != 2:
        return False
    scheme, token = parts
    if scheme.lower() != "bearer":
        return False
    return hmac.compare_digest(token.strip(), expected_token)
