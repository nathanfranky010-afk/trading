"""Capture the warehouse through its actual PostgreSQL tables; no RPC, migrations or shared schemas."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

from app.analytics import quant_capture
from app.analytics.liquidity import MODEL_VERSION
from app.analytics.pipeline import INGESTION, TRADES
from app.database.models import (
    Base, Block, BlockchainEvent, CollectionCheckpoint, Extrinsic, LiquidityEstimate,
    MarketTransaction, SubnetLifecycle, SubnetPoolSnapshot,
)
from app.database.research_guard import assert_migration_database


@pytest.fixture
def warehouse():
    url = os.environ.get("BTIS_TEST_DATABASE_URL")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    assert_migration_database(make_url(url).database)
    db = create_engine(url, isolation_level="REPEATABLE READ")
    schema = "quant_capture_" + uuid4().hex
    engine = db.execution_options(schema_translate_map={Base.metadata.schema: schema})
    tables = [model.__table__ for model in (Block, Extrinsic, BlockchainEvent, CollectionCheckpoint, SubnetLifecycle,
                                            SubnetPoolSnapshot, LiquidityEstimate, MarketTransaction)]
    try:
        with engine.begin() as conn:
            assert_migration_database(conn.scalar(select(func.current_database())))
            conn.execute(CreateSchema(schema))
            Base.metadata.create_all(conn, tables=tables)
            for table in tables:
                if table.dialect_options["postgresql"].get("partition_by"):
                    parent = f"{schema}.{table.name}"
                    conn.exec_driver_sql(f"CREATE TABLE {parent}_fixture PARTITION OF {parent} DEFAULT")
        yield engine
    finally:
        with db.begin() as conn:
            assert_migration_database(conn.scalar(select(func.current_database())))
            conn.execute(DropSchema(schema, cascade=True, if_exists=True))
        db.dispose()


def seed(engine):
    now = datetime.now(timezone.utc)
    with Session(engine) as session, session.begin():
        for block, age in ((9, -30), (10, -10), (11, 60)):
            session.add(Block(block_number=block, block_hash=str(block), parent_hash=str(block - 1),
                              block_time=now + timedelta(seconds=age), source="live", spec_version=492, event_count=int(block == 10)))
        for key in (INGESTION, TRADES):
            session.add(CollectionCheckpoint(stream=key, last_block=10, last_hash="10"))
        session.add_all([
            SubnetLifecycle(id=1, netuid=1, first_seen_block=1, registered_at_block=1, ended_block=5, market_kind="alpha_amm"),
            SubnetLifecycle(id=2, netuid=1, first_seen_block=6, registered_at_block=6, market_kind="alpha_amm"),
            SubnetLifecycle(id=3, netuid=2, first_seen_block=7, registered_at_block=7, market_kind="alpha_amm"),
            SubnetLifecycle(id=4, netuid=3, first_seen_block=10, registered_at_block=10, market_kind="alpha_amm"),
        ])
        session.flush()
        session.add(SubnetPoolSnapshot(lifecycle_id=2, block_number=10, spot_price_rao=123, tao_reserve_rao=300,
                                       alpha_reserve_rao=100, tao_in_emission_rao=8))
        session.add(BlockchainEvent(block_number=10, event_index=0, phase="ApplyExtrinsic", module="SubtensorModule",
                                    event_name="StakeAdded", attributes=[], attribute_shape="tuple"))
        session.flush()
        session.add(MarketTransaction(lifecycle_id=2, block_number=10, event_index=0, tx_type="alpha_buy",
                                      coldkey="test-wallet", tao_rao=12300, tao_gross_rao=12300, fee_rao=6, fee_asset="TAO"))
        for amount, stale in ((100, False), (101, True)):
            session.add(LiquidityEstimate(lifecycle_id=2, block_number=10, model_version=MODEL_VERSION, size_rao=amount,
                                          direction="tao_to_alpha", output_rao=230, slippage_rao=3, fee_rao=1,
                                          quoted_at=now, stale=stale))


def read_tip(engine):
    with Session(engine) as session:
        quant_capture._read_only(session)
        assert session.scalar(text("SHOW transaction_read_only")) == "on"
        assert session.scalar(text("SHOW transaction_isolation")) == "repeatable read"
        return quant_capture.capture_tip(session, "test-network", 2)


def test_capture_attests_snapshot_and_reads_exact_classified_flows(warehouse, monkeypatch):
    seed(warehouse)
    monkeypatch.setattr(quant_capture, "create_engine", lambda *args, **kwargs: warehouse)
    frame = quant_capture.export_tip(os.environ["BTIS_TEST_DATABASE_URL"], "test-network", 2)
    assert frame.block == 10 and frame.block_hash == frame.successor.parent_hash == "10"
    assert frame.runtime_spec_version == 492
    assert frame.decision_at < frame.successor.block_time
    visible = frame.visible(2)
    assert set(visible) == {2, 3, 4}
    assert visible[2].market.spot_price_rao == 123 and visible[2].tao_in_emission_rao == 8
    assert visible[2].quote("tao_to_alpha", 100).output_rao == 230
    assert visible[2].quote("tao_to_alpha", 101) is None
    assert visible[2].trades[0].tao_net_rao == 12294
    assert visible[3].market.spot_price_rao is None and visible[3].trades == ()
    assert visible[4].trades is None  # registered mid-scan
    with Session(warehouse) as session, session.begin():
        session.get(Block, 11).block_time = frame.decision_at - timedelta(seconds=1)
    with pytest.raises(ValueError, match="successor"):
        quant_capture.export_tip(os.environ["BTIS_TEST_DATABASE_URL"], "test-network", 2)


@pytest.mark.parametrize("change", ["event_count", "unclassified", "broken_chain", "wrong_checkpoint", "lag"])
def test_capture_incomplete_trade_scan_is_not_observed_zero(warehouse, change):
    seed(warehouse)
    with Session(warehouse) as session, session.begin():
        if change == "event_count":
            session.get(Block, 9).event_count = 5
        elif change == "unclassified":
            session.delete(session.get(MarketTransaction, (10, 0)))
        elif change == "broken_chain":
            session.get(Block, 10).parent_hash = "orphaned"
        elif change == "wrong_checkpoint":
            session.get(CollectionCheckpoint, TRADES).last_hash = "fork"
        else:
            session.get(CollectionCheckpoint, TRADES).last_block = 9
    assert all(c.trades is None for c in read_tip(warehouse).captures)


def test_capture_rejects_unsafe_target_before_connect_and_invalid_numeric(monkeypatch):
    monkeypatch.setattr(quant_capture, "create_engine", lambda *a, **k: pytest.fail("opened a connection"))
    with pytest.raises(RuntimeError, match="refusing"):
        quant_capture.export_tip("postgresql://localhost/btis", "finney", 2)
    for value in ("NaN", "Infinity", "-1", "2.5"):
        assert quant_capture._rao(Decimal(value)) is None
    assert quant_capture._rao(Decimal(10**77 + 7)) == 10**77 + 7
