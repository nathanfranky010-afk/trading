"""Decode chain text fields without calling the SDK."""

from __future__ import annotations


def decode_chain_text(value: object) -> str | None:
    """Token symbols and names arrive as UTF-8 byte lists or plain strings."""
    if value is None:
        return None
    if isinstance(value, str):
        return value
    if isinstance(value, (bytes, bytearray)):
        return value.decode("utf-8")
    if isinstance(value, list) and all(isinstance(item, int) for item in value):
        return bytes(value).decode("utf-8")
    return str(value)
