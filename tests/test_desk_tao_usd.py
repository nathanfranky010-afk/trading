"""The desk TAO/USD quote is read-only. A missing price stays unavailable."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.api.app import create_app
from app.api.tao_usd import clear_cache, quote_document


class _Scalars:
    def __init__(self, row: object) -> None:
        self.row = row

    def first(self) -> object:
        return self.row


class _Session:
    def __init__(self, row: object) -> None:
        self.row = row

    def scalars(self, _statement: object) -> _Scalars:
        return _Scalars(self.row)

    def close(self) -> None:
        return None


def test_a_stored_price_is_used_and_the_public_read_is_not() -> None:
    clear_cache()
    row = SimpleNamespace(price_usd=Decimal("198.57"), observed_at=datetime(2026, 11, 27, tzinfo=timezone.utc))

    def fetch() -> str:
        raise AssertionError("public price")

    document = quote_document(_Session(row), fetch=fetch)
    assert document["available"] is True
    assert document["price_usd"] == "198.57"
    assert document["source"] == "warehouse"


def test_a_public_price_is_cached_and_a_failure_stays_unavailable() -> None:
    clear_cache()
    calls = {"n": 0}

    def fetch() -> str:
        calls["n"] += 1
        return "250.5"

    first = quote_document(_Session(None), now=10, fetch=fetch)
    second = quote_document(_Session(None), now=20, fetch=fetch)
    assert first == second
    assert first["source"] == "coingecko"
    assert calls["n"] == 1
    clear_cache()

    def fail() -> str:
        raise OSError("down")

    missing = quote_document(_Session(None), now=1, fetch=fail)
    assert missing == {"available": False, "price_usd": None, "source": None, "observed_at": None}


def test_the_desk_route_returns_the_quote(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.api.app.quote_document",
        lambda session: {"available": False, "price_usd": None, "source": None, "observed_at": None},
    )
    client = TestClient(create_app(lambda: _Session(None), auth=None, close_sessions=False))
    response = client.get("/v1/desk/tao-usd")
    assert response.status_code == 200
    assert response.json()["available"] is False
