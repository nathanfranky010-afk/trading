"""Publish and bucket reads stay bounded. The published rows match a full scan."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.analytics.market import (
    WINDOW_SECONDS,
    LifecycleView,
    MarketInputs,
    PoolPoint,
    overview_row,
    reduced_head_pools,
    reduced_window_pools,
    subnet_rows,
)
from app.analytics.pipeline import BlockFact, _closed_buckets, _closed_group
from app.processing.candles import bucket_start, spot_candle

START = datetime(2026, 11, 19, tzinfo=timezone.utc)


def _history() -> tuple[LifecycleView, ...]:
    lifecycles = (
        LifecycleView(1, 64, "alpha_amm", 10, 10),
        LifecycleView(2, 83, "alpha_amm", 10, 10, ended_block=5000),
        LifecycleView(9, 0, "root", 0, 0),
    )
    return lifecycles


def _pools() -> tuple[PoolPoint, ...]:
    pools = []
    for index in range(1500):
        when = START + timedelta(seconds=12 * index)
        # A later block can carry an earlier timestamp. Coverage uses block numbers.
        skewed = when if index % 17 else START + timedelta(seconds=12 * (index % 40))
        for lifecycle, reserve in ((1, 1_000 + index), (2, None if index % 29 == 0 else 2_000 + index)):
            pools.append(PoolPoint(1000 + index, skewed, lifecycle, reserve, 10, 5_000 + index))
        if index % 5 == 0:
            pools.append(PoolPoint(1000 + index, skewed, 9, 9_000, None, 1))
    return tuple(pools)


def _signature(row) -> tuple | None:
    if row is None:
        return None
    return (
        row.window,
        row.bucket_start,
        row.as_of_block,
        row.coverage_start_block,
        row.coverage_end_block,
        row.observed,
        row.liquidity_tao_rao,
        row.tao_usd_return,
        row.model_version,
    )


def test_reduced_pools_match_a_full_history_scan() -> None:
    lifecycles = _history()
    pools = _pools()
    full = MarketInputs(lifecycles, pools)
    as_of = 1000 + 1499
    for window in WINDOW_SECONDS:
        bounded = MarketInputs(lifecycles, reduced_window_pools(pools, as_of, window))
        assert _signature(overview_row(bounded, window)) == _signature(overview_row(full, window))
        assert len(bounded.pools) <= len(lifecycles) + 4
    head = reduced_head_pools(pools, as_of)
    assert len(head) <= len(lifecycles)
    full_rows = subnet_rows(full, as_of)
    thin_rows = subnet_rows(MarketInputs(lifecycles, head), as_of)
    assert [row.lifecycle_id for row in thin_rows] == [row.lifecycle_id for row in full_rows]
    for thin, original in zip(thin_rows, full_rows):
        assert thin.tao_reserve_rao == original.tao_reserve_rao
        assert thin.alpha_reserve_rao == original.alpha_reserve_rao
        assert thin.spot_price_rao == original.spot_price_rao
        assert thin.age_blocks == original.age_blocks
    assert len(pools) > 3000
    assert len(head) < 10


def test_open_high_low_close_does_not_need_the_whole_price_list() -> None:
    prices = [5, 9, 1, 4, 7]
    full = spot_candle(prices)
    compact = spot_candle([prices[0], max(prices), min(prices), prices[-1]])
    assert compact.open_price_rao == full.open_price_rao
    assert compact.high_price_rao == full.high_price_rao
    assert compact.low_price_rao == full.low_price_rao
    assert compact.close_price_rao == full.close_price_rao


def test_closed_buckets_stream_without_keeping_every_block() -> None:
    facts = [
        BlockFact(number, START + timedelta(seconds=12 * offset), 495)
        for offset, number in enumerate(range(10, 80))
    ]
    end = facts[-1].number

    class _Block:
        def __init__(self, fact: BlockFact) -> None:
            self.block_time = fact.time

    class _Result:
        def __init__(self, rows: list[tuple]) -> None:
            self.rows = rows

        def yield_per(self, _size: int):
            yield from self.rows

    class _Session:
        def get(self, _model, key: int):
            for fact in facts:
                if fact.number == key:
                    return _Block(fact)
            return None

        def execute(self, _query):
            return _Result([(fact.number, fact.time, fact.spec) for fact in facts if fact.number <= end])

    streamed = list(_closed_buckets(_Session(), "5m", end, None))
    width = timedelta(seconds=WINDOW_SECONDS["5m"])
    grouped: dict[datetime, list[BlockFact]] = {}
    for fact in facts:
        grouped.setdefault(bucket_start(fact.time, "5m"), []).append(fact)
    numbers = {fact.number for fact in facts}
    reference = []
    for start, inside in sorted(grouped.items()):
        if start + width > facts[-1].time:
            continue
        before = inside[0].number - 1
        after = inside[-1].number + 1
        if before not in numbers or after not in numbers:
            continue
        if inside[-1].number - inside[0].number + 1 != len(inside):
            continue
        if len({fact.spec for fact in inside}) != 1:
            continue
        reference.append((start, inside))
    assert [(start, [fact.number for fact in inside]) for start, inside in streamed] == [
        (start, [fact.number for fact in inside]) for start, inside in reference
    ]
    assert streamed
    rejected = _closed_group(START, facts[:2], facts[2].number, None, facts[-1].time, width, None)
    assert rejected is None
