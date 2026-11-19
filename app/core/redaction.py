"""Redact secrets from log lines and error text."""

from __future__ import annotations

import re

_USERINFO = re.compile(r"((?:ws|wss|postgres(?:ql)?(?:\+\w+)?|https?)://)([^/\s:@]+):([^/\s@]+)@")
_BEARER = re.compile(r"(?i)(authorization:\s*bearer\s+)\S+")
_ASSIGNED_SECRET = re.compile(
    r"(?i)\b((?:api[_-]?key|token|password|secret)=)\S+"
)


def redact(text: str) -> str:
    """Hide URL userinfo, bearer tokens, and obvious key assignments."""
    hidden = _USERINFO.sub(r"\1\2:***@", text)
    hidden = _BEARER.sub(r"\1***", hidden)
    hidden = _ASSIGNED_SECRET.sub(r"\1***", hidden)
    return hidden
