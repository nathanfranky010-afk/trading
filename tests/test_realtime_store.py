"""Shadow Redis windows. fakeredis stands in for the server. The flag off never connects."""

from __future__ import annotations

from pathlib import Path

import fakeredis
from app.config.loader import load_config
from app.realtime.facts import BlockFacts, SubnetFact, aggregate_block, flow_legs, price_change
from app.realtime.store import BLOCKS_PER_BAR, FeatureStore
from app.realtime.sync import shadow_sync


def _store(**kwargs) -> FeatureStore:
    return FeatureStore(fakeredis.FakeRedis(), **kwargs)


def _block(number: int, digest: str, subnets: dict[int, SubnetFact]) -> BlockFacts:
    return BlockFacts(block_number=number, block_hash=digest, subnets=subnets)


def _fact(volume: int, net: int, spot: int | None, whale_buy: int = 0, whale_sell: int = 0, events: int = 0) -> SubnetFact:
    return SubnetFact(
        volume_rao=volume,
        net_flow_rao=net,
        whale_buy_rao=whale_buy,
        whale_sell_rao=whale_sell,
        whale_events=events,
        spot_rao=spot,
    )


def test_the_window_drops_the_oldest_block_as_the_newest_arrives() -> None:
    store = _store(block_window=3, bar_window=4)
    for number in range(1, 5):
        store.apply(_block(number, f"h{number}", {7: _fact(10 * number, number, 100 + number)}))
    view = store.read(7)
    assert view.blocks == 3
    brute = store.brute_force(7)
    assert view.volume_rao == brute["volume_rao"] == 20 + 30 + 40
    assert view.net_flow_rao == 2 + 3 + 4
    assert store.tip() == 4
    assert store.client.zrange("btis:rt:blocks", 0, -1) == [b"2", b"3", b"4"]


def test_a_replaced_hash_recomputes_the_totals() -> None:
    store = _store(block_window=5, bar_window=4)
    store.apply(_block(1, "first", {7: _fact(10, 10, 100, whale_buy=5, events=1)}))
    store.apply(_block(2, "second", {7: _fact(3, -3, 110)}))
    store.apply(_block(1, "first", {7: _fact(10, 10, 100, whale_buy=5, events=1)}))
    assert store.read(7).volume_rao == 13
    store.apply(_block(1, "rewritten", {7: _fact(40, -5, 90, whale_sell=7, events=1)}))
    view = store.read(7)
    brute = store.brute_force(7)
    assert view.volume_rao == brute["volume_rao"] == 43
    assert view.net_flow_rao == brute["net_flow_rao"] == -8
    assert view.whale_net_rao == brute["whale_buy_rao"] - brute["whale_sell_rao"] == -7
    assert view.price_change_rao == brute["price_change_rao"] == 20


def test_running_totals_match_a_brute_force_recompute() -> None:
    store = _store(block_window=25, bar_window=8)
    for number in range(1, 40):
        store.apply(
            _block(
                number,
                f"h{number}",
                {
                    3: _fact(number, 1 if number % 2 == 0 else -2, 1_000 + number, whale_buy=number, events=1),
                    9: _fact(5, -1, None if number % 5 == 0 else 50 + number),
                },
            )
        )
    for netuid in (3, 9):
        view = store.read(netuid)
        brute = store.brute_force(netuid)
        assert view.volume_rao == brute["volume_rao"]
        assert view.net_flow_rao == brute["net_flow_rao"]
        assert view.whale_buy_rao == brute["whale_buy_rao"]
        assert view.whale_events == brute["whale_events"]
        assert view.price_change_rao == brute["price_change_rao"]
        assert view.blocks == 25


def test_long_bars_keep_mean_reversion_closes_and_drop_the_oldest() -> None:
    store = _store(block_window=BLOCKS_PER_BAR, bar_window=3)
    for number in range(BLOCKS_PER_BAR * 4):
        store.apply(_block(number, f"b{number}", {1: _fact(1, 1, 10 + number)}))
    bars = store.read_bars(1)
    assert bars.bars == 3
    assert bars.closes_rao == (
        10 + BLOCKS_PER_BAR * 2 - 1,
        10 + BLOCKS_PER_BAR * 3 - 1,
        10 + BLOCKS_PER_BAR * 4 - 1,
    )
    assert bars.volume_rao == BLOCKS_PER_BAR * 3
    assert bars.price_change_rao == bars.closes_rao[-1] - bars.closes_rao[0]
    assert bars.read_seconds >= 0


def test_hydration_rebuilds_an_empty_store() -> None:
    rows = [_block(number, f"h{number}", {4: _fact(number, number, 1000 + number)}) for number in range(6)]
    first = _store(block_window=4, bar_window=4)
    assert first.hydrate(rows) == 6
    again = _store(block_window=4, bar_window=4)
    again.client.flushdb()
    assert again.hydrate(rows) == 6
    assert again.read(4).volume_rao == first.read(4).volume_rao == 2 + 3 + 4 + 5
    assert again.read(4).price_change_rao == (1000 + 5) - (1000 + 2)


def test_flag_off_does_not_open_redis(monkeypatch) -> None:
    def refuse(*_args, **_kwargs):
        raise AssertionError("redis was opened")

    monkeypatch.setattr("redis.Redis.from_url", refuse)
    settings = load_config(
        require_database=False,
        environ={},
        env_file=Path("/tmp/btis-no-such-env-file"),
    )
    assert settings.realtime.enabled is False
    assert settings.realtime.block_window == 25
    assert settings.realtime.bar_window == 64
    shadow_sync(None, settings)

    enabled = load_config(
        require_database=False,
        environ={"BTIS_REALTIME_ENABLED": "false", "BTIS_REDIS_URL": "redis://127.0.0.1:6379/0"},
        env_file=Path("/tmp/btis-no-such-env-file"),
    )
    assert enabled.realtime.enabled is False
    shadow_sync(None, enabled)


def test_a_rewritten_block_outside_the_short_window_recomputes_its_bar() -> None:
    store = _store(block_window=2, bar_window=4)
    store.apply(_block(0, "open", {7: _fact(10, 10, 100)}))
    store.apply(_block(BLOCKS_PER_BAR, "next", {7: _fact(5, 5, 200)}))
    store.apply(_block(BLOCKS_PER_BAR + 1, "tip", {7: _fact(7, -1, 210)}))
    assert store.read(7).volume_rao == 12
    assert store.read_bars(7).closes_rao == (100, 210)
    assert store.read_bars(7).volume_rao == 22
    store.apply(_block(0, "rewritten", {7: _fact(40, -4, 80)}))
    assert store.read(7).volume_rao == 12
    assert store.read(7).net_flow_rao == 4
    bars = store.read_bars(7)
    assert bars.closes_rao == (80, 210)
    assert bars.volume_rao == 52
    assert bars.net_flow_rao == 0
    assert store.brute_force(7)["volume_rao"] == 12


def test_enabled_without_a_url_does_not_connect(monkeypatch) -> None:
    def refuse(*_args, **_kwargs):
        raise AssertionError("redis was opened")

    monkeypatch.setattr("redis.Redis.from_url", refuse)
    settings = load_config(
        require_database=False,
        environ={"BTIS_REALTIME_ENABLED": "true"},
        env_file=Path("/tmp/btis-no-such-env-file"),
    )
    assert settings.realtime.enabled is True
    assert settings.realtime.redis_url is None
    shadow_sync(None, settings)


def test_aggregate_matches_flow_and_whale_definitions() -> None:
    facts = aggregate_block(
        trades=[
            (7, "alpha_buy", 100, 100),
            (7, "alpha_sell", 40, 40),
            (7, "stake_transfer", 9, 9),
        ],
        whales=[
            (7, 1, "large_buy", 80),
            (7, 1, "large_buy", 80),
            (7, 2, "large_sell", 15),
            (7, 3, "large_transfer", 1000),
        ],
        spots={7: 500},
    )
    assert flow_legs("alpha_buy", 100, 3, 100) == (97, 100)
    assert flow_legs("alpha_sell", 40, 1, 40) == (None, 40)
    assert flow_legs("stake_transfer", 9, 0, None) is None
    row = facts[7]
    assert (row.volume_rao, row.net_flow_rao) == (140, 60)
    assert (row.whale_buy_rao, row.whale_sell_rao, row.whale_events) == (80, 15, 2)
    assert price_change([None, 500, 530]) == 30
