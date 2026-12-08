"""Realtime returns, bar quotes, and the top-50 correlation universe."""

from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace

from app.paper.quotes import TRADED
from app.paper.universe import (
    CorrelationRow,
    choose_correlation,
    quote_block_window,
    quote_query_start,
    quote_candidates,
    universe_contains,
)
from app.paper.worker import returns_provider

WHEN_BLOCK = 100


def test_realtime_passes_stored_returns(monkeypatch) -> None:
    calls = []

    def fake(session, lifecycle_id, as_of_block):
        calls.append((lifecycle_id, as_of_block))
        return (Decimal("0.01"), Decimal("-0.02"))

    monkeypatch.setattr("app.paper.worker.spot_returns", fake)
    signal = SimpleNamespace(lifecycle_id=4, as_of_block=20)
    load = returns_provider(None, signal, {})
    assert calls == []
    assert load() == (Decimal("0.01"), Decimal("-0.02"))
    assert calls == [(4, 20)]
    assert load() == (Decimal("0.01"), Decimal("-0.02"))
    assert calls == [(4, 20)]


def test_quotes_cover_every_bar_and_skip_the_outside_subnet() -> None:
    start, end = quote_block_window(90, 175, 150)
    assert (start, end) == (90, 175)
    signals = []
    for block in (100, 125, 175):
        for lifecycle_id in (1, 2):
            signals.append(SimpleNamespace(lifecycle_id=lifecycle_id, as_of_block=block, action="BUY", signal_id=f"{lifecycle_id}-{block}"))
    signals.append(SimpleNamespace(lifecycle_id=1, as_of_block=100, action="SELL", signal_id="1-100-sell"))
    signals.append(SimpleNamespace(lifecycle_id=1, as_of_block=50, action="BUY", signal_id="old"))
    signals.append(SimpleNamespace(lifecycle_id=1, as_of_block=176, action="BUY", signal_id="future"))
    universe = {100: {1}, 125: {1}, 175: {1}}
    chosen = quote_candidates(signals, start=start, end=end, in_universe=lambda lifecycle_id, block: lifecycle_id in universe.get(block, set()))
    assert {(row.lifecycle_id, row.as_of_block, row.action) for row in chosen} == {
        (1, 100, "BUY"),
        (1, 100, "SELL"),
        (1, 125, "BUY"),
        (1, 175, "BUY"),
    }
    assert TRADED["BUY"] == "tao_to_alpha"
    bounded_start, bounded_end = quote_block_window(1, 500, 150)
    assert bounded_start == 350 and bounded_end == 500
    assert quote_query_start(1, 500, 150) == 349
    assert quote_query_start(90, 175, 150) == 90


def test_outside_universe_and_empty_7d_rows() -> None:
    rows = (
        CorrelationRow(10, "24h", "pearson", "alpha_tao", 1, 2, Decimal("0.4"), 40),
        CorrelationRow(30, "7d", "pearson", "alpha_tao", 1, 2, None, 200),
        CorrelationRow(30, "24h", "pearson", "alpha_tao", 1, 3, None, 40),
        CorrelationRow(30, "24h", "pearson", "alpha_tao", 3, 4, Decimal("0.2"), 40),
    )
    assert universe_contains(rows, 2, 30) is False
    assert universe_contains(rows, 1, 30) is True
    assert choose_correlation(rows, 1, 30) == rows[0]
    inactive = (
        CorrelationRow(30, "24h", "pearson", "alpha_tao", 18, 1, None, 40),
        CorrelationRow(30, "24h", "pearson", "alpha_tao", 1, 3, Decimal("0.2"), 40),
    )
    assert universe_contains(inactive, 18, 30) is True
    assert choose_correlation(inactive, 18, 30) is None
