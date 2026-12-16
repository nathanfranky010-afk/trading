"""Block intake updates the feature store. The flag off does not open Redis."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

fakeredis = pytest.importorskip("fakeredis")

from app.analytics.pipeline import anomaly_scored_buckets, select_anomaly_starts
from app.config.loader import load_config
from app.realtime.facts import BlockFacts, SubnetFact
from app.realtime.store import FeatureStore
from app.realtime.sync import announce, maybe_intake, reconcile_notifies


def _fact(volume: int, spot: int) -> SubnetFact:
    return SubnetFact(volume_rao=volume, net_flow_rao=volume, spot_rao=spot)


def _block(number: int, digest: str, volume: int, spot: int) -> BlockFacts:
    return BlockFacts(block_number=number, block_hash=digest, subnets={7: _fact(volume, spot)})


def test_a_candle_gap_does_not_drop_scored_buckets() -> None:
    width = timedelta(minutes=5)
    start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    gap_at = start + timedelta(days=4)
    starts = []
    moment = start
    while moment < start + timedelta(days=5):
        if gap_at <= moment < gap_at + timedelta(hours=3):
            moment += width
            continue
        starts.append(moment)
        moment += width
    evaluated = gap_at + timedelta(hours=4)
    kept = select_anomaly_starts(starts, evaluated, width, 30)
    assert anomaly_scored_buckets(starts, evaluated, width, 30) == anomaly_scored_buckets(kept, evaluated, width, 30)
    assert any(after - before != width for before, after in zip(kept, kept[1:]))


def test_a_same_hash_refresh_replaces_provisional_facts() -> None:
    store = FeatureStore(fakeredis.FakeRedis(), block_window=5, bar_window=4)
    store.apply(_block(1, "hash", 0, 100))
    assert store.read(7).volume_rao == 0
    assert store.apply(_block(1, "hash", 40, 100)) == "unchanged"
    assert store.read(7).volume_rao == 0
    assert store.apply(_block(1, "hash", 40, 100), refresh=True) == "refreshed"
    assert store.read(7).volume_rao == 40
    assert store.apply(_block(1, "hash", 40, 100), refresh=True) == "unchanged"


def test_provisional_whales_do_not_enter_the_totals() -> None:
    store = FeatureStore(fakeredis.FakeRedis(), block_window=5, bar_window=4)
    fact = SubnetFact(volume_rao=5, net_flow_rao=5, whale_buy_rao=80, whale_sell_rao=10, whale_events=1, spot_rao=100)
    provisional = BlockFacts(block_number=1, block_hash="hash", subnets={7: fact}, whales_provisional=True)
    store.apply(provisional)
    view = store.read(7)
    assert view.volume_rao == 5
    assert (view.whale_buy_rao, view.whale_sell_rao, view.whale_events) == (0, 0, 0)
    assert store.brute_force(7)["whale_buy_rao"] == 0
    assert store.apply(
        BlockFacts(block_number=1, block_hash="hash", subnets={7: fact}, whales_provisional=False),
        refresh=True,
    ) == "refreshed"
    assert store.read(7).whale_buy_rao == 80


def test_a_reconcile_does_not_publish_unless_strategy_notices_are_on() -> None:
    from types import SimpleNamespace

    quiet = SimpleNamespace(strategy_on_block=False)
    loud = SimpleNamespace(strategy_on_block=True)
    assert reconcile_notifies("refreshed", quiet) is False
    assert reconcile_notifies("inserted", quiet) is False
    assert reconcile_notifies("inserted", loud) is True
    assert reconcile_notifies("refreshed", loud) is False


def test_an_unchanged_block_is_not_announced() -> None:
    class Client:
        def __init__(self) -> None:
            self.messages = []

        def publish(self, channel, message) -> None:
            self.messages.append((channel, message))

    client = Client()
    row = _block(24, "h", 1, 1)
    announce(client, row, "unchanged")
    announce(client, row, "inserted")
    assert len(client.messages) == 1
    assert b"bar_closed" in client.messages[0][1].encode() or "bar_closed" in client.messages[0][1]
    assert "true" in client.messages[0][1]


def test_intake_off_does_not_open_redis(monkeypatch) -> None:
    def refuse(*_args, **_kwargs):
        raise AssertionError("redis was opened")

    monkeypatch.setattr("redis.Redis.from_url", refuse)
    settings = load_config(
        require_database=False,
        environ={"BTIS_REALTIME_ENABLED": "true", "BTIS_REDIS_URL": "redis://127.0.0.1:6379/0"},
        env_file=Path("/tmp/btis-no-such-env-file"),
    )
    assert settings.realtime.intake is False
    maybe_intake(object(), settings, [1])
    enabled = load_config(
        require_database=False,
        environ={
            "BTIS_REALTIME_ENABLED": "true",
            "BTIS_REDIS_URL": "redis://127.0.0.1:6379/0",
            "BTIS_REALTIME_INTAKE": "true",
        },
        env_file=Path("/tmp/btis-no-such-env-file"),
    )
    assert enabled.realtime.intake is True
