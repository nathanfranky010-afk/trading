"""A warm history read must see a bar that started before the previous decision."""

import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from app.database.models import Base, Block, CapitalFlow, MarketCandle, SubnetLifecycle
from app.database.pool_lookup import OpeningReserveCache
from app.strategy.publish import HistoryCache, _load_history
from tests.isolation import isolated_schemas

WHEN = datetime(2026, 12, 1, tzinfo=timezone.utc)
BAR = timedelta(minutes=5)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    return url


def _partitions(connection, schema: str) -> None:
    for table in ("market_candles", "capital_flows"):
        partitioned = connection.exec_driver_sql(
            "SELECT relkind = 'p' FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            f"WHERE n.nspname = '{schema}' AND c.relname = '{table}'"
        ).scalar()
        if partitioned:
            connection.exec_driver_sql(
                f"CREATE TABLE {schema}.{table}_default PARTITION OF {schema}.{table} DEFAULT"
            )


def _candle(lifecycle_id: int, start: datetime, close: int) -> MarketCandle:
    return MarketCandle(
        lifecycle_id=lifecycle_id,
        interval="5m",
        candle_basis="spot_state",
        bucket_start=start,
        close_price_rao=Decimal(close),
    )


def _flow(lifecycle_id: int, start: datetime) -> CapitalFlow:
    return CapitalFlow(
        lifecycle_id=lifecycle_id,
        interval="5m",
        bucket_start=start,
        user_buy_tao_rao=Decimal(2),
        user_sell_tao_rao=Decimal(1),
        user_net_tao_rao=Decimal(1),
    )


def _bars(history) -> set[tuple[int, datetime, int]]:
    return {
        (lifecycle_id, start, int(row.close_price_rao))
        for lifecycle_id, rows in history.candles.items()
        for start, row in rows.items()
    }


def test_a_bar_closed_after_the_decision_matches_a_full_read(monkeypatch) -> None:
    monkeypatch.setattr("app.strategy.publish.latest_snapshots", lambda *_args, **_kwargs: [])
    monkeypatch.setattr(OpeningReserveCache, "get", lambda self, session, ids, block: {})
    with isolated_schemas(_url(), [Base.metadata]) as (engine, schemas):
        with engine.begin() as connection:
            _partitions(connection, schemas["btis"])
        with Session(engine) as session:
            lives = []
            for netuid in (1, 2):
                life = SubnetLifecycle(
                    netuid=netuid, registered_at_block=1, mechanism=1,
                    market_kind="alpha_amm", first_seen_block=1,
                )
                session.add(life)
                lives.append(life)
            session.flush()
            first = Block(
                block_number=10, block_hash="history-a", block_time=WHEN + BAR + timedelta(seconds=10), source="live",
            )
            second = Block(
                block_number=20, block_hash="history-b", parent_hash="history-a",
                block_time=WHEN + 2 * BAR + timedelta(seconds=10), source="live",
            )
            session.add_all([first, second])
            for life in lives:
                session.add(_candle(life.id, WHEN, 100))
                session.add(_flow(life.id, WHEN))
            session.commit()
            ids = [life.id for life in lives]
            warm = HistoryCache()
            _load_history(session, ids, session.get(Block, 10), history_cache=warm)
            # The next bar started before the first decision. It is written afterward.
            session.add(_candle(ids[0], WHEN + BAR, 200))
            session.add(_flow(ids[0], WHEN + BAR))
            session.commit()
            _load_history(session, [ids[0]], session.get(Block, 20), history_cache=warm)
            session.add(_candle(ids[1], WHEN + BAR, 300))
            session.add(_flow(ids[1], WHEN + BAR))
            session.commit()
            incremental = _load_history(session, ids, session.get(Block, 20), history_cache=warm)
            full = _load_history(session, ids, session.get(Block, 20), history_cache=HistoryCache())
            assert _bars(incremental) == _bars(full)
            assert len(_bars(full)) == 4
            assert {start for _life, start, _close in _bars(incremental)} == {WHEN, WHEN + BAR}


def _prepare(monkeypatch):
    monkeypatch.setattr("app.strategy.publish.latest_snapshots", lambda *_args, **_kwargs: [])
    monkeypatch.setattr(OpeningReserveCache, "get", lambda self, session, ids, block: {})


def test_the_first_read_stops_at_the_history_window(monkeypatch) -> None:
    _prepare(monkeypatch)
    decision = WHEN + timedelta(minutes=5 * 200)
    recent = decision - timedelta(minutes=50)
    ancient = decision - timedelta(minutes=5 * 200)
    with isolated_schemas(_url(), [Base.metadata]) as (engine, schemas):
        with engine.begin() as connection:
            _partitions(connection, schemas["btis"])
        with Session(engine) as session:
            life = SubnetLifecycle(
                netuid=1, registered_at_block=1, mechanism=1, market_kind="alpha_amm", first_seen_block=1,
            )
            session.add(life)
            session.flush()
            session.add(Block(block_number=10, block_hash="window", block_time=decision, source="live"))
            session.add(_candle(life.id, ancient, 1))
            session.add(_candle(life.id, recent, 2))
            session.commit()
            loaded = _load_history(session, [life.id], session.get(Block, 10), history_cache=HistoryCache())
            assert _bars(loaded) == {(life.id, recent, 2)}


def test_bars_older_than_the_strategy_window_match_a_full_read(monkeypatch) -> None:
    _prepare(monkeypatch)
    monkeypatch.setattr("app.strategy.publish.history_retention", lambda *_args, **_kwargs: timedelta(minutes=30))
    decision = WHEN + timedelta(hours=3)
    kept = decision - timedelta(minutes=10)
    with isolated_schemas(_url(), [Base.metadata]) as (engine, schemas):
        with engine.begin() as connection:
            _partitions(connection, schemas["btis"])
        with Session(engine) as session:
            life = SubnetLifecycle(
                netuid=1, registered_at_block=1, mechanism=1, market_kind="alpha_amm", first_seen_block=1,
            )
            session.add(life)
            session.flush()
            session.add(Block(block_number=10, block_hash="evict", block_time=decision, source="live"))
            session.add(_candle(life.id, WHEN, 1))
            session.add(_candle(life.id, kept, 2))
            session.add(_flow(life.id, WHEN))
            session.add(_flow(life.id, kept))
            session.commit()
            warm = _load_history(session, [life.id], session.get(Block, 10), history_cache=HistoryCache())
            full = _load_history(session, [life.id], session.get(Block, 10), history_cache=HistoryCache())
            assert _bars(warm) == _bars(full) == {(life.id, kept, 2)}
            assert {start for rows in warm.flows.values() for start in rows} == {kept}


def test_a_refresh_loads_a_bar_outside_the_trailing_window(monkeypatch) -> None:
    _prepare(monkeypatch)
    decision = WHEN + timedelta(hours=2)
    near = decision - timedelta(minutes=1)
    missed = decision - timedelta(hours=1)
    with isolated_schemas(_url(), [Base.metadata]) as (engine, schemas):
        with engine.begin() as connection:
            _partitions(connection, schemas["btis"])
        with Session(engine) as session:
            life = SubnetLifecycle(
                netuid=1, registered_at_block=1, mechanism=1, market_kind="alpha_amm", first_seen_block=1,
            )
            session.add(life)
            session.flush()
            session.add(Block(block_number=10, block_hash="refresh", block_time=decision, source="live"))
            session.add(_candle(life.id, near, 5))
            session.commit()
            cache = HistoryCache()
            cache.refresh_passes = 1
            assert cache.note_pass(decision) is False
            _load_history(session, [life.id], session.get(Block, 10), history_cache=cache)
            session.add(_candle(life.id, missed, 9))
            session.commit()
            stale = _load_history(session, [life.id], session.get(Block, 10), history_cache=cache)
            assert (life.id, missed, 9) not in _bars(stale)
            assert cache.note_pass(decision) is True
            refreshed = _load_history(session, [life.id], session.get(Block, 10), history_cache=cache)
            full = _load_history(session, [life.id], session.get(Block, 10), history_cache=HistoryCache())
            assert _bars(refreshed) == _bars(full)
            assert {(life.id, near, 5), (life.id, missed, 9)} <= _bars(refreshed)
