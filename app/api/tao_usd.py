"""Read-only TAO/USD quote for the market desk.

A stored CoinGecko row is preferred. Otherwise one public simple-price read
is cached in this process. Nothing is written, signed, or submitted.
"""

from __future__ import annotations

import time
from decimal import Decimal, InvalidOperation
from typing import Callable

import httpx
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database.models import TaoPriceHistory

PUBLIC_URL = "https://api.coingecko.com/api/v3/simple/price"
TTL_SECONDS = 60.0
_cache: tuple[float, dict] | None = None


def quote_document(session: Session, *, now: float | None = None, fetch: Callable[[], str | None] | None = None) -> dict:
    """One quote. `available` is false when neither the warehouse nor the public read has a price."""
    stored = _stored(session)
    if stored is not None:
        return stored
    clock = time.monotonic() if now is None else now
    return _public(clock, fetch or _fetch)


def clear_cache() -> None:
    global _cache
    _cache = None


def _stored(session: Session) -> dict | None:
    try:
        row = session.scalars(
            select(TaoPriceHistory)
            .where(TaoPriceHistory.price_usd.is_not(None))
            .order_by(TaoPriceHistory.observed_at.desc())
            .limit(1)
        ).first()
    except SQLAlchemyError:
        return None
    if row is None or row.price_usd is None:
        return None
    observed = row.observed_at.isoformat() if row.observed_at is not None else None
    return _ready(format(row.price_usd, "f"), "warehouse", observed)


def _public(now: float, fetch: Callable[[], str | None]) -> dict:
    global _cache
    if _cache is not None and now - _cache[0] < TTL_SECONDS:
        return _cache[1]
    try:
        price = fetch()
    except Exception:
        price = None
    document = _missing() if price is None or not _positive(price) else _ready(price, "coingecko", None)
    _cache = (now, document)
    return document


def _fetch() -> str | None:
    response = httpx.get(
        PUBLIC_URL,
        params={"ids": "bittensor", "vs_currencies": "usd"},
        headers={"accept": "application/json"},
        timeout=3.0,
    )
    response.raise_for_status()
    raw = response.json().get("bittensor", {}).get("usd")
    if raw is None:
        return None
    try:
        price = Decimal(str(raw))
    except InvalidOperation:
        return None
    if price <= 0:
        return None
    return format(price, "f")


def _positive(price: str) -> bool:
    try:
        return Decimal(price) > 0
    except InvalidOperation:
        return False


def _ready(price: str, source: str, observed_at: str | None) -> dict:
    return {"available": True, "price_usd": price, "source": source, "observed_at": observed_at}


def _missing() -> dict:
    return {"available": False, "price_usd": None, "source": None, "observed_at": None}
