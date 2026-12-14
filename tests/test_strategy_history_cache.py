"""A warm history cache matches a full reread, including EMA and regime persistence."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

from app.strategy.momentum import MomentumStrategy
from app.strategy.publish import HistoryCache, _History, _cached_view, _quotes, _subnet_frame
from app.strategy.regime import _active

WHEN = datetime(2026, 12, 1, tzinfo=timezone.utc)
BAR = timedelta(minutes=5)


def _block(number: int, moment: datetime):
    return SimpleNamespace(block_number=number, block_time=moment)


def _candle(lifecycle_id: int, start: datetime, close: int):
    return SimpleNamespace(
        lifecycle_id=lifecycle_id,
        bucket_start=start,
        close_price_rao=Decimal(close),
        high_price_rao=Decimal(close),
        low_price_rao=Decimal(close),
    )


def _flow(lifecycle_id: int, start: datetime, buy: int, sell: int):
    return SimpleNamespace(
        lifecycle_id=lifecycle_id,
        interval="5m",
        bucket_start=start,
        user_buy_tao_rao=Decimal(buy),
        user_sell_tao_rao=Decimal(sell),
        user_net_tao_rao=Decimal(buy - sell),
        reserve_delta_tao_rao=Decimal(0),
    )


def _quote(lifecycle_id: int, block: int, output: int, size: int = 1_000_000_000):
    return SimpleNamespace(
        lifecycle_id=lifecycle_id,
        block_number=block,
        direction="tao_to_alpha",
        size_rao=Decimal(size),
        output_rao=Decimal(output),
        fee_rao=Decimal(1),
        slippage_rao=Decimal(0),
        price_impact=Decimal("0.01"),
        stale=False,
        model_version="btas-liquidity-v1",
        quoted_at=WHEN,
    )


def _regime(lifecycle_id: int, block: int, label: str):
    return SimpleNamespace(
        lifecycle_id=lifecycle_id,
        as_of_block=block,
        label=label,
        confidence=Decimal("0.9"),
        evidence={"reason": "fixture", "t": "0"},
        volatility_label="normal",
    )


def _absorb(cache: HistoryCache, candles, flows, quotes, regimes) -> None:
    for row in candles:
        cache.add_candle(None, row)
    for row in flows:
        cache.add_flow(None, row)
    grouped: dict[int, list] = {}
    for row in quotes:
        grouped.setdefault(row.lifecycle_id, []).append(row)
    for lifecycle_id, rows in grouped.items():
        cache.replace_quotes(None, lifecycle_id, rows)
    for row in regimes:
        cache.add_regime(None, row)


def _decision(frame):
    return MomentumStrategy().evaluate_bars(frame.closes_rao, frame.volumes_rao, frame.net_flow_rao, False)


def test_a_warm_cache_matches_a_full_read_and_keeps_the_earlier_bars() -> None:
    starts = [WHEN + BAR * step for step in range(80)]
    candles = [_candle(7, start, 1_000_000 + step * 10_000) for step, start in enumerate(starts[:40])]
    candles += [_candle(7, start, 5_000_000) for start in starts[40:]]
    flows = [_flow(7, start, 2_000_000, 500_000) for start in starts]
    quotes = [_quote(7, 10, 100), _quote(7, 80, 900), _quote(7, 80, 800, size=2_000_000_000)]
    regimes = [
        _regime(7, 1, "bullish"),
        _regime(7, 2, "bullish"),
        _regime(7, 40, "bearish"),
        _regime(7, 80, "bearish"),
    ]
    decision = _block(80, starts[-1] + BAR)
    full = HistoryCache()
    _absorb(full, candles, flows, quotes, regimes)
    warm = HistoryCache()
    _absorb(warm, candles[:40], flows[:40], quotes[:1], regimes[:3])
    warm.seen.add(7)
    _absorb(warm, candles[40:], flows[40:], quotes[1:], regimes[3:])
    tail = HistoryCache()
    _absorb(tail, candles[40:], flows[40:], quotes[1:], regimes[3:])

    full_view = _cached_view(full, [7], decision)
    warm_view = _cached_view(warm, [7], decision)
    tail_view = _cached_view(tail, [7], decision)
    assert full_view[0] == warm_view[0]
    assert full_view[1] == warm_view[1]
    assert full_view[2] == warm_view[2]
    assert full_view[3] == warm_view[3]
    assert [item.block_number for item in warm_view[2][7]] == [80, 80]
    assert _quotes(quotes, 80) == warm_view[2][7]

    def frame(view):
        history = _History({}, view[0], view[1], view[2], view[3], {7: 0})
        return _subnet_frame(
            7, history, decision,
            regime_map=None, regime_map_enabled=False, regime_uncertain_max_abs_t=Decimal("1"), market_trades=(),
        )

    full_frame = frame(full_view)
    warm_frame = frame(warm_view)
    tail_frame = frame(tail_view)
    assert _decision(warm_frame) == _decision(full_frame)
    assert _decision(tail_frame) != _decision(full_frame)
    assert _active(warm_frame.regime_history, 40, 2) == _active(full_frame.regime_history, 40, 2)
    assert _active(tail_frame.regime_history, 40, 2) != _active(full_frame.regime_history, 40, 2)
