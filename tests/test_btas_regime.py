"""Regime rules on hand-computed log returns. METHODS_PROPOSAL.md section 8.1."""

from __future__ import annotations

from decimal import Decimal

from app.analytics.correlation import (
    baseline_sigma,
    classify,
    index_returns,
    log_return,
    regime_stats,
)
from app.analytics.scoring import regime_factor
from app.config.settings import RegimeSettings

SMALL = RegimeSettings(lookback="5m", min_active_returns=1, min_coverage="0.9", vol_baseline_windows=1)
FULL = RegimeSettings()
MAPPING = {"bullish": 100, "sideways": 50, "high_volatility": 25, "bearish": 0, "ambiguous": 0}
TOLERANCE = Decimal("1e-7")


def _d(*values: str) -> list[Decimal | None]:
    return [Decimal(value) for value in values]


def _close(value: Decimal | None, expected: str) -> bool:
    return value is not None and abs(value - Decimal(expected)) < TOLERANCE


def test_bullish_example() -> None:
    stats = regime_stats(_d("0.02", "0.01", "0.03", "0.02"), 4)
    assert stats.total == Decimal("0.08")
    assert _close(stats.sigma, "0.0070710678")
    assert _close(stats.t, "5.6568542")
    label, volatility, evidence = classify(stats, sigma_base=None, settings=SMALL)
    assert (label, volatility) == ("bullish", None)
    assert evidence["rule"] == 3 and evidence["sigma_base"] is None


def test_bearish_mirror() -> None:
    stats = regime_stats(_d("-0.02", "-0.01", "-0.03", "-0.02"), 4)
    assert classify(stats, sigma_base=None, settings=SMALL)[0] == "bearish"


def test_sideways_example() -> None:
    stats = regime_stats(_d("0.01", "-0.01", "0.01", "-0.01"), 4)
    assert stats.total == 0 and stats.sigma == Decimal("0.01") and stats.t == 0
    label, _, evidence = classify(stats, sigma_base=None, settings=SMALL)
    assert label == "sideways" and evidence["reason"] == "flat"


def test_ambiguous_example_maps_to_zero() -> None:
    stats = regime_stats(_d("0.03", "0.01", "0.00", "-0.01"), 4)
    assert _close(stats.sigma, "0.0147902651")
    assert _close(stats.t, "1.0141851")
    label, _, evidence = classify(stats, sigma_base=None, settings=SMALL)
    assert (label, evidence["reason"], evidence["rule"]) == ("uncertain", "ambiguous_trend", 7)
    assert regime_factor(label, evidence["reason"], MAPPING) == Decimal(0)


def test_high_volatility_and_trend_precedence() -> None:
    weak = regime_stats(_d("0.04", "-0.03", "0.02", "-0.02"), 4)
    assert abs(weak.t) < SMALL.t_trend
    label, volatility, evidence = classify(weak, sigma_base=weak.sigma / Decimal("2.5"), settings=SMALL)
    assert (label, volatility) == ("high_volatility", "high")
    assert _close(Decimal(evidence["volatility_ratio"]), "2.5")
    strong = regime_stats(_d("0.02", "0.01", "0.03", "0.02"), 4)
    label, volatility, _ = classify(strong, sigma_base=strong.sigma / Decimal("2.5"), settings=SMALL)
    assert (label, volatility) == ("bullish", "high")
    calm, volatility, _ = classify(strong, sigma_base=strong.sigma, settings=SMALL)
    assert (calm, volatility) == ("bullish", "normal")


def test_insufficient_history_is_null_for_the_score() -> None:
    returns = [Decimal("0.001")] * 250 + [None] * 38
    stats = regime_stats(returns, 288)
    assert stats.observed == 250 < Decimal("0.9") * 288
    label, volatility, evidence = classify(stats, sigma_base=None, settings=FULL)
    assert (label, volatility, evidence["reason"], evidence["rule"]) == ("uncertain", None, "insufficient_history", 1)
    assert regime_factor(label, evidence["reason"], MAPPING) is None


def test_stale_inactive_and_unseen_are_uncertain() -> None:
    moving = regime_stats(_d("0.02", "0.01", "0.03", "0.02"), 4)
    assert classify(moving, sigma_base=None, settings=SMALL, stale=True)[2]["reason"] == "stale_spot"
    assert classify(moving, sigma_base=None, settings=SMALL, seen=False)[2]["reason"] == "insufficient_history"
    flat = regime_stats(_d("0", "0", "0", "0"), 4)
    assert flat.t is None
    assert classify(flat, sigma_base=None, settings=SMALL)[2]["reason"] == "inactive_price"
    few = regime_stats([Decimal("0.01")] + [Decimal(0)] * 287, 288)
    assert classify(few, sigma_base=None, settings=FULL)[2]["reason"] == "inactive_price"


def test_regime_factor_mapping() -> None:
    assert regime_factor("bullish", "trend", MAPPING) == Decimal(100)
    assert regime_factor("sideways", "flat", MAPPING) == Decimal(50)
    assert regime_factor("high_volatility", "volatility", MAPPING) == Decimal(25)
    assert regime_factor("bearish", "trend", MAPPING) == Decimal(0)
    assert regime_factor("uncertain", "stale_spot", MAPPING) is None
    assert regime_factor(None, None, MAPPING) is None


def test_baseline_needs_every_window() -> None:
    settings = RegimeSettings(lookback="5m", min_active_returns=1, vol_baseline_windows=3)
    windows = [_d("0.01", "-0.01"), _d("0.02", "-0.02"), _d("0.03", "-0.03")]
    assert baseline_sigma(windows, 2, settings) == Decimal("0.02")
    assert baseline_sigma(windows[:2], 2, settings) is None
    assert baseline_sigma(windows[:2] + [[None, None]], 2, settings) is None


def test_log_return_and_reserve_weighted_index() -> None:
    assert log_return(Decimal(110), Decimal(100)) == (Decimal(110) / Decimal(100)).ln()
    assert log_return(None, Decimal(100)) is None
    assert log_return(Decimal(0), Decimal(100)) is None
    index = index_returns({1: _d("0.01", "0.02"), 2: _d("0.03", "-0.02")}, {1: Decimal(300), 2: Decimal(100)})
    assert index == [Decimal("0.015"), Decimal("0.01")]
