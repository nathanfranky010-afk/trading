"""Bearer tokens. Only the SHA-256 of a token is stored; the token is shown once."""

from __future__ import annotations

import hashlib
import secrets

PREFIX = "btis_"


def new_token() -> tuple[str, str]:
    token = PREFIX + secrets.token_urlsafe(32)
    return token, token_hash(token)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
