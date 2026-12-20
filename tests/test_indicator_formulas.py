"""Hand-checked EMA, RSI, MACD, Bollinger, and ATR. Gaps and flat prices stay undefined."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from app.analytics.indicators.compute import ClosePoint, indicator_rows
from app.analytics.indicators.formulas import atr, bollinger, ema, macd, rsi
from app.config.loader import load_config, project_root

D = Decimal


def test_ema_is_seeded_with_the_sma_then_uses_the_smoothing_constant() -> None:
    series = ema([D(10), D(20), D(30), D(40)], 3)
    assert series[:2] == [None, None]
    assert series[2] == D(20)
    assert series[3] == D(30)
    broken = ema([D(10), D(20), None, D(10), D(30)], 2)
    assert broken[1] == D(15)
    assert broken[3] is None
    assert broken[4] == D(20)


def test_rsi_wilder_zero_loss_and_flat_prices() -> None:
    measured = rsi([D(10), D(12), D(11)], 2)
    assert measured[2] == D(200) / D(3)
    assert rsi([D(1), D(2), D(3)], 2)[2] == D(100)
    assert rsi([D(5), D(5), D(5)], 2)[2] is None
    assert rsi([D(1)], 14) == [None]


def test_macd_line_signal_and_histogram() -> None:
    closes = [D(index) for index in range(1, 40)]
    line, signal, histogram = macd(closes, fast=3, slow=5, signal=2)
    assert line[3] is None
    assert line[4] == ema(closes, 3)[4] - ema(closes, 5)[4]
    assert signal[4] is None
    assert histogram[5] == line[5] - signal[5]


def test_bollinger_uses_the_population_standard_deviation() -> None:
    bands = bollinger([D(2), D(4)], 2, D(2))
    assert bands[0] is None
    assert bands[1] == (D(3), D(5), D(1))
    flat = bollinger([D(7), D(7)], 2, D(2))
    assert flat[1] == (D(7), D(7), D(7))


def test_atr_is_the_wilder_mean_of_true_range_and_a_gap_resets_it() -> None:
    highs = [D(10), D(12), D(11)]
    lows = [D(8), D(9), D(7)]
    closes = [D(9), D(11), D(8)]
    series = atr(highs, lows, closes, 2)
    assert series[0] is None
    assert series[1] == D("2.5")
    assert series[2] == D("3.25")
    reset = atr([D(10), None, D(10), D(12)], [D(8), None, D(8), D(9)], [D(9), None, D(9), D(11)], 2)
    assert reset[1] is None
    assert reset[2] is None
    assert reset[3] == (D(2) + D(3)) / D(2)


def test_a_gap_does_not_publish_an_ema_across_the_missing_bucket() -> None:
    start = datetime(2026, 11, 28, tzinfo=timezone.utc)
    points = [
        ClosePoint(1, start, 10),
        ClosePoint(2, start + timedelta(seconds=300), 20),
        ClosePoint(3, start + timedelta(seconds=900), 10),
        ClosePoint(4, start + timedelta(seconds=1200), 30),
    ]
    rows = indicator_rows(1, "5m", points, as_of_block=4, as_of_time=start + timedelta(seconds=1500), sma_length=2, ema_lengths=(2,))
    ema_rows = [row for row in rows if row.indicator == "ema"]
    assert [row.value for row in ema_rows] == [None, D(15), None, D(20)]
    assert all(row.method_version == "btas-indicators-v1" for row in ema_rows)
    assert ema_rows[-1].as_of_block == 4


def test_indicator_config_loads_the_approved_lengths() -> None:
    settings = load_config(
        project_root() / "config" / "base.yaml",
        require_database=False,
        environ={},
        env_file=project_root() / "missing.env",
    )
    assert settings.btas.indicators is not None
    assert settings.btas.indicators.version == "btas-indicators-v1"
    assert settings.btas.indicators.ema_lengths == [12, 26, 50]
    assert settings.btas.indicators.incremental is False
    assert settings.btas.indicators.warmup_bars == 500
