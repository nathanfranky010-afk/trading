"""Block intake updates the feature store. The flag off does not open Redis."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

fakeredis = pytest.importorskip("fakeredis")

from app.analytics.pipeline import anomaly_candle_floor
from app.config.loader import load_config
from app.realtime.facts import BlockFacts, SubnetFact
from app.realtime.store import FeatureStore
from app.realtime.sync import announce, maybe_intake


def _fact(volume: int, spot: int) -> SubnetFact:
    return SubnetFact(volume_rao=volume, net_flow_rao=volume, spot_rao=spot)


def _block(number: int, digest: str, volume: int, spot: int) -> BlockFacts:
    return BlockFacts(block_number=number, block_hash=digest, subnets={7: _fact(volume, spot)})


def test_the_anomaly_window_is_a_short_tail() -> None:
    moment = datetime(2026, 12, 16, tzinfo=timezone.utc)
    width = timedelta(minutes=5)
    assert anomaly_candle_floor(None, width, 30) is None
    assert anomaly_candle_floor(moment, width, 30) == moment - width * 32


def test_a_same_hash_refresh_replaces_provisional_facts() -> None:
    store = FeatureStore(fakeredis.FakeRedis(), block_window=5, bar_window=4)
    store.apply(_block(1, "hash", 0, 100))
    assert store.read(7).volume_rao == 0
    assert store.apply(_block(1, "hash", 40, 100)) == "unchanged"
    assert store.read(7).volume_rao == 0
    assert store.apply(_block(1, "hash", 40, 100), refresh=True) == "refreshed"
    assert store.read(7).volume_rao == 40
    assert store.apply(_block(1, "hash", 40, 100), refresh=True) == "unchanged"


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
