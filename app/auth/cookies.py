"""HMAC-SHA256 signed session cookies. The payload names the user, session version, and expiry."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from dataclasses import dataclass

COOKIE_NAME = "btis_session"


@dataclass(frozen=True)
class SessionClaim:
    user_id: int
    version: int
    expires: int


def sign(claim: SessionClaim, secret: str) -> str:
    body = _b64(json.dumps({"u": claim.user_id, "v": claim.version, "e": claim.expires}, separators=(",", ":")).encode())
    return f"{body}.{_mac(body, secret)}"


def read(value: str | None, secret: str, *, now: int) -> SessionClaim | None:
    if not value or value.count(".") != 1:
        return None
    body, mac = value.split(".")
    if not hmac.compare_digest(mac, _mac(body, secret)):
        return None
    try:
        payload = json.loads(_unb64(body))
        claim = SessionClaim(int(payload["u"]), int(payload["v"]), int(payload["e"]))
    except (ValueError, KeyError, TypeError):
        return None
    if claim.expires <= now:
        return None
    return claim


def _mac(body: str, secret: str) -> str:
    return _b64(hmac.new(secret.encode("utf-8"), b"session:" + body.encode("ascii"), hashlib.sha256).digest())


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
