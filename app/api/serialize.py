"""JSON helpers. Rao and bit integers are strings so they survive a JavaScript client."""

from __future__ import annotations

import base64
import json
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from app.core.errors import QualityError


def rao(value: Decimal | int | None) -> str | None:
    if value is None:
        return None
    return str(int(value))


def ratio(value: Decimal | None) -> str | None:
    if value is None:
        return None
    return format(value, "f")


def utc(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def encode_cursor(value: int | str) -> str:
    raw = json.dumps({"v": value}, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).decode()


def decode_cursor(cursor: str) -> int | str:
    try:
        payload = json.loads(base64.urlsafe_b64decode(cursor.encode()))
        value = payload["v"]
    except (KeyError, ValueError, json.JSONDecodeError) as exc:
        raise QualityError("cursor is not valid") from exc
    if not isinstance(value, (int, str)):
        raise QualityError("cursor is not valid")
    return value


def page(items: list[Any], limit: int) -> tuple[list[Any], str | None]:
    if len(items) <= limit:
        return items, None
    kept = items[:limit]
    return kept, "more"
