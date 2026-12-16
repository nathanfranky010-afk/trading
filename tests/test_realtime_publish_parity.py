"""The block path and publish._evaluate_block agree on the same rows.

Entries, a held exit, and the v1202 challenger are all in that comparison.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import delete, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.database.models import (
    Base,
    Block,
    CapitalFlow,
    CollectionCheckpoint,
    MarketCandle,
    MarketRegime,
    SubnetLifecycle,
    SubnetPoolSnapshot,
)
from app.database.models.btps import BtpsBase, PaperAccount, PaperSnapshot
from app.database.models.btss import BtssBase, SignalFactor, SignalHistory, StrategyReview, StrategySelection, StrategySignal
from app.realtime.decide import record_from_store
from app.strategy.configuration import insert_version
from app.strategy.publish import INPUT_VERSION, _evaluate_block, _publisher_settings, research_registry
from tests.isolation import isolated_schemas

WHEN = datetime(2026, 12, 1, tzinfo=timezone.utc)
BAR = timedelta(minutes=5)
BLOCK = 900


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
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


def _signature(session, lifecycle_ids: list[int]) -> list[tuple]:
    rows = session.scalars(select(StrategySignal).where(StrategySignal.lifecycle_id.in_(lifecycle_ids))).all()
    return sorted(
        (int(row.version_id), row.action, tuple(row.reasons or []), int(row.lifecycle_id), row.input_version)
        for row in rows
    )


def _clear(session, lifecycle_ids: list[int]) -> None:
    rows = session.scalars(select(StrategySignal).where(StrategySignal.lifecycle_id.in_(lifecycle_ids))).all()
    ids = [row.signal_id for row in rows]
    if not ids:
        return
    session.execute(delete(SignalFactor).where(SignalFactor.signal_id.in_(ids)))
    session.execute(delete(SignalHistory).where(SignalHistory.signal_id.in_(ids)))
    session.execute(delete(StrategySignal).where(StrategySignal.signal_id.in_(ids)))
    session.flush()


def test_the_block_path_matches_publish_on_entries_exits_and_the_challenger(monkeypatch) -> None:
    monkeypatch.setattr("app.strategy.publish.latest_snapshots", lambda session, ids, block: [
        SubnetPoolSnapshot(
            block_number=BLOCK, lifecycle_id=lifecycle_id,
            tao_reserve_rao=Decimal(1_000_000_000), alpha_reserve_rao=Decimal(1_000_000_000),
            spot_price_rao=Decimal(100),
        )
        for lifecycle_id in ids
    ])
    with isolated_schemas(_url(), [Base.metadata, BtssBase.metadata, BtpsBase.metadata]) as (engine, schemas):
        with engine.begin() as connection:
            _partitions(connection, schemas["btis"])
        with Session(engine) as session:
            session.add(Block(
                block_number=BLOCK, block_hash="0xparity", block_time=WHEN + 40 * BAR, spec_version=493, source="live",
            ))
            open_life = SubnetLifecycle(
                netuid=11, registered_at_block=4, mechanism=1, market_kind="alpha_amm", first_seen_block=1,
            )
            held_life = SubnetLifecycle(
                netuid=12, registered_at_block=8, mechanism=1, market_kind="alpha_amm", first_seen_block=1,
            )
            session.add_all([open_life, held_life])
            session.flush()
            for life, last in ((open_life, 993), (held_life, 100)):
                for index in range(32):
                    close = 1_000 + index if index < 31 else last
                    start = WHEN + index * BAR
                    session.add(MarketCandle(
                        lifecycle_id=life.id, interval="5m", candle_basis="spot_state", bucket_start=start,
                        open_price_rao=Decimal(close), high_price_rao=Decimal(close), low_price_rao=Decimal(close),
                        close_price_rao=Decimal(close),
                    ))
                    session.add(CapitalFlow(
                        lifecycle_id=life.id, interval="5m", bucket_start=start,
                        user_buy_tao_rao=Decimal(3), user_sell_tao_rao=Decimal(1), user_net_tao_rao=Decimal(2),
                    ))
                session.add(MarketRegime(
                    scope="subnet", lifecycle_id=life.id, as_of_block=BLOCK, model_version="parity",
                    label="sideways",
                ))
            account = PaperAccount(
                name="parity-book", opened_at=WHEN, initial_tao_rao=Decimal(10_000_000_000),
                statement="parity", mode="REALTIME_PAPER", run_id="parity", execution_enabled=False,
            )
            session.add(account)
            session.flush()
            session.add(PaperSnapshot(
                account_id=account.id, block_number=BLOCK, as_of=WHEN + 40 * BAR,
                cash_tao_rao=Decimal(1_000_000_000), reserved_rao=Decimal(0), realized_tao_rao=Decimal(0),
                holdings_rao={str(held_life.id): 50},
            ))
            stamp = str(open_life.id)
            parent = insert_version(
                session, "mean_reversion", {"lookback": 30}, hypothesis="parent", origin="HUMAN",
                saved_at=WHEN, parent_version_id=None, version_label=f"27-{stamp}",
            )
            child = insert_version(
                session, "mean_reversion", {"lookback": 30, "stop_enabled": True}, hypothesis="stop on",
                origin="HUMAN", saved_at=WHEN, parent_version_id=parent.id, version_label=f"1202-{stamp}",
            )
            for row in (parent, child):
                session.add(StrategyReview(
                    version_id=row.id, reviewer="Nathan", status="APPROVED", evidence="parity",
                    execution_enabled=False, reviewed_at=WHEN,
                ))
            session.add(StrategySelection(strategy_id="mean_reversion", version_id=parent.id, selected_at=WHEN))
            from app.strategy.coverage import HISTORY_STREAMS
            from app.strategy.publish import INGESTION_STREAM

            session.add(CollectionCheckpoint(stream=INGESTION_STREAM, last_block=BLOCK))
            for name in HISTORY_STREAMS:
                session.add(CollectionCheckpoint(stream=name, last_block=BLOCK))
            session.flush()
            publisher = _publisher_settings().model_copy(update={
                "challengers_enabled": True, "max_challengers": 1, "regime_map_enabled": True,
            })
            ids = [open_life.id, held_life.id]
            block = session.get(Block, BLOCK)
            record_from_store(session, None, BLOCK, bar=True, publisher=publisher)
            wanted = {parent.id, child.id}
            first = [item for item in _signature(session, ids) if item[0] in wanted]
            _clear(session, ids)
            _evaluate_block(
                session, research_registry(), [open_life, held_life], block, WHEN,
                only="mean_reversion", publisher=publisher,
            )
            second = [item for item in _signature(session, ids) if item[0] in wanted]
            assert first == second
            actions = {item[1] for item in first}
            versions = {item[0] for item in first}
            assert "BUY" in actions
            assert "SELL" in actions
            assert parent.id in versions and child.id in versions
            assert {item[4] for item in first} == {INPUT_VERSION}
            held_sells = [item for item in first if item[3] == held_life.id and item[1] == "SELL" and item[0] == child.id]
            open_buys = [item for item in first if item[3] == open_life.id and item[1] == "BUY"]
            assert held_sells and open_buys


def _linked_blocks(session, start: int, end: int, opened: datetime) -> None:
    previous = None
    for number in range(start, end + 1):
        digest = f"h{number}"
        session.add(Block(
            block_number=number,
            block_hash=digest,
            parent_hash=previous,
            block_time=opened + timedelta(seconds=12 * (number - start)),
            spec_version=493,
            source="live",
        ))
        previous = digest


def _cover(session, block: int) -> None:
    from app.strategy.coverage import HISTORY_STREAMS
    from app.strategy.publish import INGESTION_STREAM

    session.add(CollectionCheckpoint(stream=INGESTION_STREAM, last_block=block))
    for name in HISTORY_STREAMS:
        session.add(CollectionCheckpoint(stream=name, last_block=block))


def test_a_notice_does_not_decide_when_the_latest_candle_is_missing(monkeypatch) -> None:
    """Chain head is 24 mod 25. The 14:15 candle is absent, so publish has no bar to close."""
    opened = datetime(2026, 12, 16, 14, 10, tzinfo=timezone.utc)
    seen = []

    def evaluate(*_args, **_kwargs):
        seen.append(_args[3].block_number)
        return (0, 0)

    monkeypatch.setattr("app.strategy.publish._evaluate_block", evaluate)
    with isolated_schemas(_url(), [Base.metadata, BtssBase.metadata]) as (engine, schemas):
        with engine.begin() as connection:
            _partitions(connection, schemas["btis"])
        with Session(engine) as session:
            _linked_blocks(session, 88, 124, opened)
            from app.database.models.btss import StrategyCheckpoint
            from app.strategy.registry import CONSUMER

            session.add(StrategyCheckpoint(consumer=CONSUMER, watermark_block=88, updated_at=opened))
            _cover(session, 124)
            session.flush()
            stored = record_from_store(session, None, 124, bar=True)
            assert stored == 0
            assert seen == []
            assert 124 % 25 == 24


def test_fast_path_decision_blocks_match_the_publisher(monkeypatch) -> None:
    """The closed 14:15 bar decides at block 113 (13 mod 25), not the 24-mod-25 notice."""
    opened = datetime(2026, 12, 16, 14, 10, tzinfo=timezone.utc)
    seen = []

    def evaluate(*_args, **_kwargs):
        seen.append(int(_args[3].block_number))
        return (0, 0)

    monkeypatch.setattr("app.strategy.publish._evaluate_block", evaluate)
    with isolated_schemas(_url(), [Base.metadata, BtssBase.metadata]) as (engine, schemas):
        with engine.begin() as connection:
            _partitions(connection, schemas["btis"])
        with Session(engine) as session:
            _linked_blocks(session, 88, 124, opened)
            life = SubnetLifecycle(
                netuid=3, registered_at_block=1, mechanism=1, market_kind="alpha_amm", first_seen_block=1,
            )
            session.add(life)
            session.flush()
            session.add(MarketCandle(
                lifecycle_id=life.id, interval="5m", candle_basis="spot_state", bucket_start=opened,
                open_price_rao=Decimal(100), high_price_rao=Decimal(100),
                low_price_rao=Decimal(100), close_price_rao=Decimal(100),
            ))
            from app.database.models.btss import StrategyCheckpoint
            from app.strategy.publish import _decision_block, _pending_decisions
            from app.strategy.registry import CONSUMER

            session.add(StrategyCheckpoint(consumer=CONSUMER, watermark_block=88, updated_at=opened))
            _cover(session, 124)
            session.flush()
            coverage = _decision_block(session, 124)
            expected = _pending_decisions(session, 88, coverage)
            stored = record_from_store(session, None, 124, bar=True)
            assert stored == 0
            assert tuple(seen) == expected
            assert expected == (113,)
            assert 113 % 25 == 13
            assert 124 not in seen
