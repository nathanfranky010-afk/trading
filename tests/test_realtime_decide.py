"""Bar decisions from Redis match the strategy function on the same inputs."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

fakeredis = pytest.importorskip("fakeredis")

from app.realtime.decide import context_from_store, decide, handle_block, listen, series_context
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


def test_a_bar_notice_does_not_also_run_the_mid_bar_path() -> None:
    seen = {"bar": [], "block": []}
    assert handle_block({"block": 24, "bar_closed": False}, on_bar=seen["bar"].append, on_block=seen["block"].append) == "block"
    assert seen == {"bar": [], "block": [24]}
    assert handle_block({"block": 49, "bar_closed": True}, on_bar=seen["bar"].append, on_block=seen["block"].append) == "bar"
    assert seen == {"bar": [49], "block": [24]}


def test_notices_do_not_starve_the_scheduled_pass() -> None:
    class Pub:
        def get_message(self, timeout=None):
            return {"type": "message", "data": '{"block": 1, "bar_closed": false}'}

    ticks = {"n": 0}

    def clock():
        ticks["n"] += 1
        return ticks["n"]

    calls = {"fallback": 0, "block": 0}
    flags = {"stop": False}

    def stop():
        if calls["fallback"] >= 1 and calls["block"] >= 1:
            flags["stop"] = True
        return flags["stop"]

    listen(
        Pub(),
        stop=stop,
        on_bar=lambda _number: None,
        on_block=lambda _number: calls.__setitem__("block", calls["block"] + 1),
        fallback=lambda: calls.__setitem__("fallback", calls["fallback"] + 1),
        timeout=3,
        clock=clock,
    )
    assert calls["block"] >= 1
    assert calls["fallback"] >= 1


def test_a_later_block_is_not_visible_at_an_earlier_decision() -> None:
    store = FeatureStore(fakeredis.FakeRedis(), block_window=25, bar_window=4)
    for number in range(30):
        store.apply(
            BlockFacts(
                block_number=number,
                block_hash=f"h{number}",
                subnets={3: SubnetFact(volume_rao=1, net_flow_rao=1, spot_rao=100 + number)},
            )
        )
    early = store.bar_series(3, as_of_block=24)
    later = store.bar_series(3, as_of_block=29)
    assert len(early) == 1
    assert early[0]["close"] == 100 + 24
    assert later[-1]["close"] == 100 + 29
    assert early[0]["close"] != later[-1]["close"]


def test_a_redis_outage_backs_off_and_warns_once(caplog) -> None:
    attempts = {"n": 0}

    class Pub:
        def get_message(self, timeout=None):
            attempts["n"] += 1
            raise ConnectionError("redis down")

    clock_at = {"t": 0.0}
    flags = {"stop": False}
    calls = {"fallback": 0}

    def clock():
        return clock_at["t"]

    def pause(step: float) -> None:
        clock_at["t"] += step
        if clock_at["t"] >= 5:
            flags["stop"] = True

    import logging

    logger = logging.getLogger("btis.realtime")
    was_disabled = logger.disabled
    logger.disabled = False
    caplog.set_level(logging.WARNING, logger="btis.realtime")
    try:
        listen(
            Pub(),
            stop=lambda: flags["stop"],
            on_bar=lambda _number: None,
            on_block=lambda _number: None,
            fallback=lambda: calls.__setitem__("fallback", calls["fallback"] + 1),
            timeout=3,
            clock=clock,
            sleep=pause,
        )
    finally:
        logger.disabled = was_disabled
    warnings = [record for record in caplog.records if "block notice wait failed" in record.message]
    assert attempts["n"] > 1
    assert calls["fallback"] >= 1
    assert calls["fallback"] < attempts["n"]
    assert len(warnings) == 1


def test_a_notice_holds_the_strategies_lock(monkeypatch) -> None:
    from app.workers.strategies import _record

    order = []

    class Guard:
        def __enter__(self):
            order.append("lock")
            return object()

        def __exit__(self, *_args):
            order.append("unlock")
            return False

    class Session:
        def __init__(self, _engine):
            return None

        def __enter__(self):
            order.append("session")
            return self

        def __exit__(self, *_args):
            return False

        def commit(self):
            order.append("commit")

        def get(self, *_args, **_kwargs):
            return None

    monkeypatch.setattr("app.database.locks.role_lock", lambda _engine, name: Guard())
    monkeypatch.setattr("sqlalchemy.orm.Session", Session)
    monkeypatch.setattr("app.realtime.decide.record_from_store", lambda *_args, **_kwargs: 1)
    settings = type("Settings", (), {"realtime": type("Realtime", (), {"inline_policy": False})()})()
    _record(object(), object(), settings, 40, bar=False, log=type("Log", (), {"info": lambda *a, **k: None, "warning": lambda *a, **k: None})())
    assert order == ["lock", "session", "commit", "unlock"]


def test_strategy_on_block_defaults_off() -> None:
    from pathlib import Path

    from app.config.loader import load_config

    settings = load_config(require_database=False, environ={}, env_file=Path("/tmp/btis-no-such-env-file"))
    assert settings.realtime.strategy_on_block is False
