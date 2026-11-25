"""Ordered BTAS pass on stored fixture blocks inside a rolled-back btis_test transaction."""

from __future__ import annotations

import asyncio
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.analytics import pipeline
from app.analytics.pipeline import (
    ANOMALIES,
    CANDLES,
    FLOWS,
    TRADES,
    WHALES,
    latest_status,
    run_pipeline,
)
from app.api.app import create_app
from app.blockchain.market import MarketStateReader
from app.config.loader import load_config, project_root
from app.database.models import (
    Block,
    BlockchainEvent,
    CapitalFlow,
    CollectionCheckpoint,
    DataQualityIssue,
    Extrinsic,
    MarketCandle,
    MarketTransaction,
    SubnetLifecycle,
    SubnetPoolSnapshot,
    WhaleEvent,
)
from app.database.partitions import ensure_block_span

from isolation import hide_committed

BASE = 70_000_000
START = datetime(2026, 11, 19, tzinfo=timezone.utc)
STEP = timedelta(seconds=12)
COUNT = 28
BUY = ["5Buyer", "5Hotkey", 3_989_600_000, 1_000_000_000, 901, 2_008_953]
SELL = ["5Seller", "5Hotkey", 7_000_000, 1_214_498_135, 901, 611_865]
WHALE = ["5Whale", "5Hotkey", 1_000_000_000_000, 5_000_000_000, 901, 503_547_722]


def _settings():
    return load_config(require_database=False, environ={}, env_file=project_root() / "missing.env")


def _open():
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    engine = create_engine(url, poolclass=NullPool)
    connection = engine.connect()
    transaction = connection.begin()
    hide_committed(connection, blocks=True, analytics=True)
    return engine, connection, transaction


def _height(index: int) -> int:
    return BASE + index


def _store(session: Session, *, count: int = COUNT, spec: int = 492, fee_rate: int | None = 33) -> SubnetLifecycle:
    ensure_block_span(session.connection(), BASE, BASE + count + 5)
    for index in range(count):
        session.add(
            Block(
                block_number=_height(index),
                block_hash=f"0x{index:064x}",
                block_time=START + (index - 1) * STEP,
                spec_version=spec,
                source="live",
            )
        )
    session.flush()
    lifecycle = SubnetLifecycle(netuid=901, registered_at_block=1, mechanism=1, market_kind="alpha_amm", first_seen_block=BASE)
    session.add(lifecycle)
    session.flush()
    for index in range(count):
        session.add(
            SubnetPoolSnapshot(
                block_number=_height(index),
                lifecycle_id=lifecycle.id,
                tao_reserve_rao=Decimal(1_000_000_000_000 + index * 1000),
                alpha_reserve_rao=Decimal(2_000_000_000_000),
                tao_in_emission_rao=Decimal(10),
                alpha_in_emission_rao=Decimal(20),
                alpha_out_emission_rao=Decimal(30),
                spot_price_rao=Decimal(5_000_000 + index),
                fee_rate=fee_rate,
            )
        )
    trades = (("StakeAdded", BUY), ("StakeRemoved", SELL), ("StakeAdded", WHALE)) if count > 6 else ()
    for event_index in range(len(trades)):
        session.add(Extrinsic(block_number=_height(6), extrinsic_index=event_index))
    session.flush()
    for event_index, (name, attributes) in enumerate(trades):
        session.add(
            BlockchainEvent(
                block_number=_height(6),
                event_index=event_index,
                extrinsic_index=event_index,
                phase="ApplyExtrinsic",
                module="SubtensorModule",
                event_name=name,
                attributes=attributes,
                attribute_shape="tuple",
            )
        )
    _ingest(session, count - 1, spec)
    session.flush()
    return lifecycle


def _ingest(session: Session, index: int, spec: int = 492) -> None:
    row = session.get(CollectionCheckpoint, "live_blocks")
    if row is None:
        row = CollectionCheckpoint(stream="live_blocks")
        session.add(row)
    row.last_block = _height(index)
    row.last_hash = f"0x{index:064x}"
    row.spec_version = spec
    session.flush()


def _count(session: Session, model) -> int:
    return session.scalar(select(func.count()).select_from(model))


def _statuses(results) -> dict[str, str]:
    return {result.stream: result.status for result in results}


def test_no_ingestion_checkpoint_runs_nothing_and_stays_not_ready() -> None:
    engine, connection, transaction = _open()
    try:
        session = Session(bind=connection)
        assert run_pipeline(session, _settings()) == []
        client = TestClient(create_app(lambda: session, auth=None, close_sessions=False))
        page = client.get("/dashboard")
        assert page.status_code == 503
        assert "not_ready" in page.text
        assert "Data not yet collected" in page.text
    finally:
        transaction.rollback()
        connection.close()
        engine.dispose()


def test_pass_stores_trades_candles_flows_and_whales_from_source_rows() -> None:
    engine, connection, transaction = _open()
    try:
        session = Session(bind=connection)
        lifecycle = _store(session)
        results = run_pipeline(session, _settings(), now=START + timedelta(hours=1))
        statuses = _statuses(results)
        assert statuses[TRADES] == "processed"
        assert statuses[CANDLES] == "processed"
        assert statuses[FLOWS] == "processed"
        assert statuses[WHALES] == "processed"
        assert statuses[ANOMALIES] == "insufficient_history"
        last = _height(COUNT - 1)
        for stream in (TRADES, CANDLES, FLOWS, WHALES):
            assert session.get(CollectionCheckpoint, stream).last_block == last
        assert session.get(CollectionCheckpoint, ANOMALIES) is None
        assert session.get(CollectionCheckpoint, "live_blocks").last_block == last

        trades = session.scalars(select(MarketTransaction).order_by(MarketTransaction.event_index)).all()
        assert [row.tx_type for row in trades] == ["alpha_buy", "alpha_sell", "alpha_buy"]
        assert {row.formula_version for row in trades} == {"stake-event-spec492-v1"}
        assert trades[1].alpha_gross_rao == Decimal(1_214_498_135 + 611_865)

        bucket = START
        spot = session.get(MarketCandle, ("spot_state", "5m", bucket, lifecycle.id))
        assert spot.open_price_rao == Decimal(5_000_000 + 1)
        assert spot.close_price_rao == Decimal(5_000_000 + 25)
        assert spot.high_price_rao == Decimal(5_000_000 + 25)
        executed = session.get(MarketCandle, ("executed_trade", "5m", bucket, lifecycle.id))
        assert executed.trade_count == 3
        assert executed.buy_tao_rao == Decimal((3_989_600_000 - 2_008_953) + (1_000_000_000_000 - 503_547_722))
        assert executed.sell_tao_rao == Decimal(7_000_000)

        flow = session.get(CapitalFlow, (lifecycle.id, "5m", bucket))
        buys = (3_989_600_000 - 2_008_953) + (1_000_000_000_000 - 503_547_722)
        assert flow.user_buy_tao_rao == Decimal(buys)
        assert flow.user_sell_tao_rao == Decimal(7_000_000)
        assert flow.user_net_tao_rao == Decimal(buys - 7_000_000)
        assert flow.reserve_delta_tao_rao == Decimal(24 * 1000)
        assert flow.protocol_residual_tao_rao == Decimal(24 * 1000 - (buys - 7_000_000))
        assert flow.emission_tao_in_rao == Decimal(25 * 10)
        assert flow.formula_version == "capital-flow-spec492-v1"
        assert session.get(CapitalFlow, (lifecycle.id, "15m", bucket)) is None

        whales = session.scalars(select(WhaleEvent).order_by(WhaleEvent.threshold_name)).all()
        assert [(row.wallet, row.event_type, row.threshold_name) for row in whales] == [
            ("5Whale", "large_buy", "absolute_tao"),
            ("5Whale", "large_buy", "reserve_fraction"),
        ]
        anomaly = latest_status(session, ANOMALIES)
        assert anomaly[0] == "insufficient_history"
        assert "30" in anomaly[1]
    finally:
        transaction.rollback()
        connection.close()
        engine.dispose()


def test_second_pass_and_a_new_session_store_no_duplicates() -> None:
    engine, connection, transaction = _open()
    try:
        session = Session(bind=connection)
        _store(session)
        run_pipeline(session, _settings(), now=START + timedelta(hours=1))
        counts = {model: _count(session, model) for model in (MarketTransaction, MarketCandle, CapitalFlow, WhaleEvent)}
        again = _statuses(run_pipeline(session, _settings(), now=START + timedelta(hours=2)))
        assert again[TRADES] == again[CANDLES] == again[FLOWS] == again[WHALES] == "up_to_date"
        session.close()
        restarted = Session(bind=connection)
        run_pipeline(restarted, _settings(), now=START + timedelta(hours=3))
        assert {model: _count(restarted, model) for model in counts} == counts
    finally:
        transaction.rollback()
        connection.close()
        engine.dispose()


def test_missing_fee_quarantines_the_event_and_withholds_the_flow() -> None:
    engine, connection, transaction = _open()
    try:
        session = Session(bind=connection)
        lifecycle = _store(session, fee_rate=None)
        run_pipeline(session, _settings(), now=START + timedelta(hours=1))
        assert _count(session, MarketTransaction) == 0
        codes = session.scalars(select(DataQualityIssue.issue_code).where(DataQualityIssue.block_number == _height(6))).all()
        assert codes == ["missing_fee", "missing_fee", "missing_fee"]
        flow = session.get(CapitalFlow, (lifecycle.id, "5m", START))
        assert flow is not None
        assert flow.user_net_tao_rao is None
        assert flow.user_buy_tao_rao is None
        assert session.get(CollectionCheckpoint, FLOWS).last_block == _height(COUNT - 1)
    finally:
        transaction.rollback()
        connection.close()
        engine.dispose()


def test_short_history_writes_no_checkpoint() -> None:
    engine, connection, transaction = _open()
    try:
        session = Session(bind=connection)
        _store(session, count=5)
        statuses = _statuses(run_pipeline(session, _settings(), now=START + timedelta(hours=1)))
        assert statuses[TRADES] == "processed"
        assert statuses[CANDLES] == "insufficient_history"
        assert statuses[FLOWS] == "insufficient_history"
        assert session.get(CollectionCheckpoint, CANDLES) is None
        assert session.get(CollectionCheckpoint, FLOWS) is None
        assert _count(session, MarketCandle) == 0
        assert _count(session, CapitalFlow) == 0
    finally:
        transaction.rollback()
        connection.close()
        engine.dispose()


def test_unsupported_runtime_stops_before_the_block() -> None:
    engine, connection, transaction = _open()
    try:
        session = Session(bind=connection)
        _store(session)
        session.get(Block, _height(20)).spec_version = 496
        session.flush()
        results = {result.stream: result for result in run_pipeline(session, _settings(), now=START + timedelta(hours=1))}
        assert results[TRADES].status == "unsupported_runtime"
        assert session.get(CollectionCheckpoint, TRADES).last_block == _height(19)
        assert "496" in results[TRADES].detail
        assert session.get(CollectionCheckpoint, CANDLES) is None
    finally:
        transaction.rollback()
        connection.close()
        engine.dispose()


def test_failed_module_keeps_its_checkpoint_and_records_the_error(monkeypatch) -> None:
    engine, connection, transaction = _open()

    def broken(*args, **kwargs):
        raise ValueError("fixture failure")

    try:
        session = Session(bind=connection)
        _store(session)
        monkeypatch.setattr(pipeline, "_flows", broken)
        statuses = _statuses(run_pipeline(session, _settings(), now=START + timedelta(hours=1)))
        assert statuses[FLOWS] == "processing_failed"
        assert statuses[WHALES] == "processed"
        assert session.get(CollectionCheckpoint, FLOWS) is None
        assert _count(session, CapitalFlow) == 0
        assert latest_status(session, FLOWS) == ("processing_failed", "ValueError: fixture failure")
        client = TestClient(create_app(lambda: session, auth=None, close_sessions=False))
        page = client.get("/dashboard")
        assert page.status_code == 200
        assert "processing_failed" in page.text
        assert "fixture failure" in page.text
    finally:
        transaction.rollback()
        connection.close()
        engine.dispose()


def test_dashboard_states_and_lifecycle_selection() -> None:
    engine, connection, transaction = _open()
    try:
        session = Session(bind=connection)
        lifecycle = _store(session)
        client = TestClient(create_app(lambda: session, auth=None, close_sessions=False))
        assert client.get("/dashboard").status_code == 503
        run_pipeline(session, _settings(), now=START + timedelta(hours=1))
        page = client.get("/dashboard")
        assert page.status_code == 200
        assert "method_not_configured" not in page.text
        for stream in ("analytics_regimes", "analytics_correlations", "analytics_scores"):
            assert latest_status(session, stream)[0] == "insufficient_history"
        assert "insufficient_history" in page.text
        assert "coverage_gap" in page.text
        assert f'<option value="{lifecycle.id}">netuid 901' in page.text
        assert "Select a lifecycle." in page.text
        chosen = client.get("/dashboard", params={"lifecycle_id": str(lifecycle.id)})
        assert chosen.status_code == 200
        assert f'<option value="{lifecycle.id}" selected>' in chosen.text
        assert "Executed trades" in chosen.text
        assert "5000025" in chosen.text
        assert "Select a lifecycle." not in chosen.text
        assert client.get("/dashboard", params={"lifecycle_id": ""}).status_code == 200
        assert client.get("/dashboard", params={"lifecycle_id": "x"}).status_code == 400
        missing = client.get("/dashboard", params={"lifecycle_id": "999999999"})
        assert missing.status_code == 404
        assert "not_found" in missing.text
    finally:
        transaction.rollback()
        connection.close()
        engine.dispose()


class _Reader:
    def __init__(self) -> None:
        self.storage_calls = 0

    async def map(self, pallet, item, height):
        assert (pallet, item) == ("Swap", "FeeRate")
        return [((104,), 40)]

    async def storage(self, pallet, item, keys, height):
        assert (pallet, item) == ("Swap", "FeeRate")
        assert keys == [0]
        self.storage_calls += 1
        return 33


def test_fee_rates_read_the_default_once_per_spec() -> None:
    reader = _Reader()
    market = MarketStateReader(reader)
    first = asyncio.run(market.fee_rates([0, 1, 104], 10, 492))
    second = asyncio.run(market.fee_rates([0, 1, 104], 11, 492))
    assert first == second == {0: 33, 1: 33, 104: 40}
    assert reader.storage_calls == 1
