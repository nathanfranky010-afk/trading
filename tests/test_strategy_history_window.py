"""The history window follows saved settings, and whale and regime name their own bars."""

from __future__ import annotations

from contextlib import nullcontext
from decimal import Decimal
from types import SimpleNamespace

from app.strategy.publish import history_bar_count
from app.strategy.regime import _active
from app.strategy.contracts import RegimeObservation
from app.strategy.whale import _price_rose, _priced_closes


def test_the_history_floor_matches_the_backtest_window() -> None:
    assert history_bar_count() == 64


def test_saved_settings_and_enabled_challengers_raise_the_window(monkeypatch) -> None:
    def selected(_session, name):
        if name == "mean_reversion":
            return SimpleNamespace(version_id=7, normalized=SimpleNamespace(parameters={"lookback": 80}))
        return None

    def challengers(_session, name, _selected_id, _limit):
        if name == "mean_reversion":
            return [({"lookback": 100}, 9)]
        return []

    session = SimpleNamespace(begin_nested=lambda: nullcontext())
    monkeypatch.setattr("app.strategy.publish.selected_configuration", selected)
    monkeypatch.setattr("app.strategy.publish.load_configuration", lambda _session, _name: None)
    monkeypatch.setattr("app.strategy.publish._challengers", challengers)
    quiet = SimpleNamespace(challengers_enabled=False, max_challengers=1, training_bars=48, eval_bars=12)
    loud = SimpleNamespace(challengers_enabled=True, max_challengers=1, training_bars=48, eval_bars=12)
    assert history_bar_count(session, quiet) == 81
    assert history_bar_count(session, loud) == 101
    monkeypatch.setattr("app.strategy.publish.selected_configuration", lambda _session, _name: None)
    wide = SimpleNamespace(challengers_enabled=False, max_challengers=1, training_bars=40, eval_bars=40)
    assert history_bar_count(session, wide) == 80


def test_whale_price_window_is_not_the_oldest_cached_close() -> None:
    closes = (10, 1, 2, 3)
    assert _priced_closes(closes, 3) == (1, 2, 3)
    assert _price_rose(_priced_closes(closes, 3)) is True
    assert _price_rose(closes) is False


def test_regime_label_window_ignores_an_older_label() -> None:
    bearish = (
        RegimeObservation(1, "bearish", Decimal("1"), "complete"),
        RegimeObservation(2, "bearish", Decimal("1"), "complete"),
    )
    bullish = RegimeObservation(100, "bullish", Decimal("1"), "complete")
    assert _active((*bearish, bullish), 100, 2, window_bars=1)[0] == "unknown"
    assert _active((*bearish, bullish), 100, 2, window_bars=10)[0] == "bearish"
