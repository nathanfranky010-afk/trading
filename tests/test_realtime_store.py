"""Shadow Redis windows. fakeredis stands in for the server. The flag off never connects."""

from __future__ import annotations

import logging
import random
import time
from contextlib import contextmanager
from pathlib import Path

import pytest

fakeredis = pytest.importorskip("fakeredis")

from app.config.loader import load_config
from app.realtime.facts import BlockFacts, SubnetFact, aggregate_block, flow_legs, price_change
from app.realtime.store import BLOCKS_PER_BAR, FeatureStore, WatchError
from app.realtime.sync import _load_redis, shadow_sync


@contextmanager
def _realtime_logs():
    """Schema tests disable existing loggers. Turn this one back on for the assertion."""
    logger = logging.getLogger("btis.realtime")
    was_disabled = logger.disabled
    logger.disabled = False
    try:
        yield
    finally:
        logger.disabled = was_disabled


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


def test_replacing_a_block_with_an_empty_one_clears_the_bar_spot() -> None:
    store = _store(block_window=5, bar_window=4)
    store.apply(_block(0, "priced", {7: _fact(5, 5, 100)}))
    store.apply(_block(1, "later", {}))
    store.apply(_block(0, "empty", {}))
    view = store.read(7)
    bars = store.read_bars(7)
    assert view.volume_rao == 0
    assert view.price_change_rao is None
    assert bars.volume_rao == 0
    assert bars.price_change_rao is None
    assert all(close is None for close in bars.closes_rao)
    assert 100 not in bars.closes_rao


def test_a_later_spot_survives_when_the_earlier_block_drops_the_netuid() -> None:
    store = _store(block_window=5, bar_window=4)
    store.apply(_block(0, "open", {7: _fact(5, 5, 100)}))
    store.apply(_block(1, "keep", {7: _fact(2, 2, 140)}))
    store.apply(_block(0, "gone", {}))
    assert store.read(7).volume_rao == 2
    assert store.read(7).price_change_rao == 0
    bars = store.read_bars(7)
    assert bars.closes_rao == (140,)
    assert bars.volume_rao == 2


def test_replacements_that_drop_netuids_match_a_brute_force_sum() -> None:
    rng = random.Random(0)
    store = _store(block_window=5, bar_window=3)
    applied: dict[int, dict[int, SubnetFact]] = {}
    for step in range(50):
        number = rng.randrange(0, 40)
        subnets = {}
        for netuid in range(4):
            if rng.random() < 0.45:
                continue
            subnets[netuid] = _fact(
                rng.randint(0, 9),
                rng.choice((-3, -1, 0, 2, 4)),
                None if rng.random() < 0.2 else 100 + rng.randint(0, 30),
                whale_buy=rng.randint(0, 5),
                whale_sell=rng.randint(0, 5),
                events=rng.randint(0, 2),
            )
        store.apply(_block(number, f"{number}-{step}", subnets))
        applied[number] = subnets
        for netuid in range(4):
            expected = _oracle(applied, block_window=5, bar_window=3, netuid=netuid)
            view = store.read(netuid)
            bars = store.read_bars(netuid)
            brute = store.brute_force(netuid)
            assert view.volume_rao == brute["volume_rao"] == expected["volume_rao"]
            assert view.net_flow_rao == brute["net_flow_rao"] == expected["net_flow_rao"]
            assert view.whale_buy_rao == brute["whale_buy_rao"] == expected["whale_buy_rao"]
            assert view.whale_sell_rao == brute["whale_sell_rao"] == expected["whale_sell_rao"]
            assert view.price_change_rao == brute["price_change_rao"] == expected["price_change_rao"]
            assert bars.volume_rao == expected["bar_volume_rao"]
            assert bars.net_flow_rao == expected["bar_net_flow_rao"]
            assert bars.price_change_rao == price_change(list(expected["closes"]))
            if bars.closes_rao:
                assert bars.closes_rao == expected["closes"]
            else:
                assert all(close is None for close in expected["closes"])


def test_exhausted_watch_retries_log_a_warning(caplog) -> None:
    store = _store()

    def busy(_facts):
        raise WatchError("busy")

    store._apply_once = busy
    with _realtime_logs(), caplog.at_level(logging.WARNING, logger="btis.realtime"):
        assert store.apply(_block(1, "h", {7: _fact(1, 1, 10)})) == "failed"
    assert "dropped after 8 watch retries" in caplog.text
    assert store.read(7).volume_rao == 0


def test_a_block_update_is_not_logged_at_info(caplog) -> None:
    store = _store()
    with _realtime_logs(), caplog.at_level(logging.DEBUG, logger="btis.realtime"):
        store.apply(_block(1, "h", {7: _fact(1, 1, 10)}))
        store.read(7)
    assert any(record.levelno == logging.DEBUG and "block=1" in record.message for record in caplog.records)
    assert not any(record.levelno == logging.INFO for record in caplog.records)


def test_a_missing_redis_client_warns_and_returns(monkeypatch, caplog) -> None:
    def missing():
        raise ImportError("no redis")

    monkeypatch.setattr("app.realtime.sync._load_redis", missing)
    settings = load_config(
        require_database=False,
        environ={"BTIS_REALTIME_ENABLED": "true", "BTIS_REDIS_URL": "redis://127.0.0.1:6379/0"},
        env_file=Path("/tmp/btis-no-such-env-file"),
    )
    with _realtime_logs(), caplog.at_level(logging.WARNING, logger="btis.realtime"):
        shadow_sync(None, settings)
    assert "btis[realtime]" in caplog.text


def test_an_unreachable_redis_gives_up_quickly() -> None:
    redis = _load_redis()
    from app.realtime.sync import connect

    client = connect(redis, "redis://192.0.2.1:6379/0")
    started = time.perf_counter()
    with pytest.raises(Exception):
        client.ping()
    assert time.perf_counter() - started < 1.0


def test_a_full_horizon_update_stays_small(tmp_path) -> None:
    netuids = 129
    horizon = BLOCKS_PER_BAR * 64
    rows = []
    for number in range(horizon):
        subnets = {
            netuid: _fact(1, 1 if netuid % 2 == 0 else -1, 1_000 + number)
            for netuid in range(netuids)
        }
        rows.append(_block(number, f"h{number}", subnets))
    store = _store(block_window=25, bar_window=64)
    started = time.perf_counter()
    assert store.hydrate(rows) == horizon
    hydrate_s = time.perf_counter() - started
    fresh = {netuid: _fact(2, -2, 5_000 + netuid) for netuid in range(netuids)}
    started = time.perf_counter()
    assert store.apply(_block(horizon, "tip", fresh)) == "inserted"
    warm_ms = (time.perf_counter() - started) * 1000
    cold = FeatureStore(store.client, block_window=25, bar_window=64)
    started = time.perf_counter()
    assert cold.apply(_block(horizon + 1, "cold", fresh)) == "inserted"
    apply_ms = (time.perf_counter() - started) * 1000
    started = time.perf_counter()
    view = cold.read(7)
    read_ms = (time.perf_counter() - started) * 1000
    started = time.perf_counter()
    snap = cold.snapshot()
    parity_ms = (time.perf_counter() - started) * 1000
    brute = cold.brute_force(7)
    assert view.blocks == 25
    assert view.volume_rao == brute["volume_rao"]
    assert len(snap) == netuids
    text = (
        f"hydrate_s={hydrate_s:.3f} warm_apply_ms={warm_ms:.2f} apply_ms={apply_ms:.2f} "
        f"read_ms={read_ms:.3f} parity_ms={parity_ms:.2f} netuids={len(snap)} blocks={horizon}\n"
    )
    Path("/opt/cursor/artifacts").mkdir(parents=True, exist_ok=True)
    (tmp_path / "realtime-benchmark.txt").write_text(text)
    Path("/opt/cursor/artifacts/realtime-benchmark.txt").write_text(text)
    print(text)
    assert apply_ms < 50
    assert read_ms < 5
    assert parity_ms < 1000
    assert hydrate_s < 30


def _oracle(applied: dict[int, dict[int, SubnetFact]], *, block_window: int, bar_window: int, netuid: int) -> dict:
    bar_ids = sorted({number // BLOCKS_PER_BAR for number in applied})
    kept = bar_ids[-bar_window:]
    kept_set = set(kept)
    retained = sorted(number for number in applied if number // BLOCKS_PER_BAR in kept_set)
    short = retained[-block_window:]
    volume = net = buy = sell = 0
    spots: list[int | None] = []
    for number in short:
        fact = applied[number].get(netuid)
        if fact is None:
            spots.append(None)
            continue
        volume += fact.volume_rao
        net += fact.net_flow_rao
        buy += fact.whale_buy_rao
        sell += fact.whale_sell_rao
        spots.append(fact.spot_rao)
    closes: list[int | None] = []
    bar_volume = bar_net = 0
    for bar in kept:
        blocks = [number for number in retained if number // BLOCKS_PER_BAR == bar]
        series = []
        for number in blocks:
            fact = applied[number].get(netuid)
            if fact is None:
                series.append(None)
                continue
            bar_volume += fact.volume_rao
            bar_net += fact.net_flow_rao
            series.append(fact.spot_rao)
        seen = [spot for spot in series if spot is not None]
        closes.append(seen[-1] if seen else None)
    return {
        "volume_rao": volume,
        "net_flow_rao": net,
        "whale_buy_rao": buy,
        "whale_sell_rao": sell,
        "price_change_rao": price_change(spots),
        "bar_volume_rao": bar_volume,
        "bar_net_flow_rao": bar_net,
        "closes": tuple(closes),
    }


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
