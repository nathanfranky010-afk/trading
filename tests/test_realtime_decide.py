"""Bar decisions from Redis match the strategy function on the same inputs."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

fakeredis = pytest.importorskip("fakeredis")

from app.realtime.decide import context_from_store, decide, handle_block, series_context
from app.realtime.facts import BlockFacts, SubnetFact
from app.realtime.store import BLOCKS_PER_BAR, FeatureStore
from app.strategy.breakout import BreakoutStrategy
from app.strategy.contracts import WhaleTrade
from app.strategy.mean_reversion import MeanReversionStrategy
from app.strategy.momentum import MomentumStrategy
from app.strategy.whale import WhaleStrategy


def _store_bars(spots: list[int], volume: int = 4, net: int = 1) -> FeatureStore:
    store = FeatureStore(fakeredis.FakeRedis(), block_window=25, bar_window=64)
    for bar, spot in enumerate(spots):
        for offset in range(BLOCKS_PER_BAR):
            number = bar * BLOCKS_PER_BAR + offset
            store.apply(
                BlockFacts(
                    block_number=number,
                    block_hash=f"h{number}",
                    subnets={3: SubnetFact(volume_rao=volume, net_flow_rao=net, spot_rao=spot + offset)},
                )
            )
    return store


def test_store_bars_match_a_direct_context() -> None:
    spots = [1_000 + index * 3 for index in range(40)]
    store = _store_bars(spots)
    moment = datetime(2026, 12, 16, tzinfo=timezone.utc)
    direct_series = store.bar_series(3)
    direct = series_context(
        lifecycle_id=9,
        netuid=3,
        block_number=40 * BLOCKS_PER_BAR - 1,
        block_time=moment,
        config_hash="same",
        series=direct_series,
        regime="range_bound",
        held=False,
        opening_reserve_rao=1_000_000_000,
    )
    loaded = context_from_store(
        store,
        lifecycle_id=9,
        netuid=3,
        block_number=40 * BLOCKS_PER_BAR - 1,
        block_time=moment,
        config_hash="same",
        regime="range_bound",
        opening_reserve_rao=1_000_000_000,
    )
    assert loaded.closes_rao == direct.closes_rao
    assert loaded.volumes_rao == direct.volumes_rao
    assert loaded.net_flow_rao == direct.net_flow_rao
    trades = (
        WhaleTrade(kind="large_buy", coldkey="a", event_index=1, tao_net_rao=50_000_000_000),
        WhaleTrade(kind="large_buy", coldkey="a", event_index=2, tao_net_rao=50_000_000_000),
    )
    for strategy in (MeanReversionStrategy(), MomentumStrategy(), BreakoutStrategy(), WhaleStrategy()):
        strategy.validate_config({})
        kwargs = dict(
            lifecycle_id=9,
            netuid=3,
            block_number=direct.as_of_block,
            block_time=moment,
            config_hash="same",
            series=direct_series,
            regime="range_bound",
            held=True,
            opening_reserve_rao=1_000_000_000,
            whale_trades=trades,
        )
        left = decide(strategy, series_context(**kwargs))
        right = decide(strategy, series_context(**{**kwargs, "series": store.bar_series(3)}))
        assert (left.action, left.reasons) == (right.action, right.reasons)


def loaded_series(store: FeatureStore):
    return store.bar_series(3)


def test_a_bar_notice_evaluates_bar_strategies_and_whale_runs_every_block() -> None:
    seen = {"bar": [], "block": []}
    assert handle_block({"block": 24, "bar_closed": False}, on_bar=seen["bar"].append, on_block=seen["block"].append) == "block"
    assert seen == {"bar": [], "block": [24]}
    assert handle_block({"block": 49, "bar_closed": True}, on_bar=seen["bar"].append, on_block=seen["block"].append) == "bar"
    assert seen == {"bar": [49], "block": [24, 49]}


def test_strategy_on_block_defaults_off() -> None:
    from pathlib import Path

    from app.config.loader import load_config

    settings = load_config(require_database=False, environ={}, env_file=Path("/tmp/btis-no-such-env-file"))
    assert settings.realtime.strategy_on_block is False
