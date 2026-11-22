"""A checkpoint appears only after the pass stores a row. The empty case stays 503."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.analytics.publish import ANALYSIS_STREAM, OVERVIEW_STREAM, publish as publish_analytics
from app.api.app import create_app
from app.database.models import Block, CollectionCheckpoint, SubnetLifecycle, SubnetPoolSnapshot
from app.database.models.btss import StrategyCheckpoint, StrategySignal
from app.database.partitions import ensure_block_span
from app.strategy.publish import publish as publish_strategies
from app.strategy.publish import research_registry
from app.strategy.registry import CONSUMER

WHEN = datetime(2026, 11, 19, tzinfo=timezone.utc)


def _session():
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    engine = create_engine(url, poolclass=NullPool)
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection)
    session.connection().exec_driver_sql("DELETE FROM btss.strategy_checkpoints")
    session.connection().exec_driver_sql("DELETE FROM btis.collection_checkpoints")
    return engine, connection, transaction, session


def _facts(session: Session, span: timedelta) -> SubnetLifecycle:
    ensure_block_span(session.connection(), 10, 12)
    session.add(Block(block_number=10, block_hash="0x10", block_time=WHEN, spec_version=492, source="live"))
    session.add(
        Block(
            block_number=11,
            block_hash="0x11",
            block_time=WHEN + span,
            spec_version=492,
            source="live",
        )
    )
    session.flush()
    lifecycle = SubnetLifecycle(
        netuid=901,
        registered_at_block=1,
        mechanism=1,
        market_kind="alpha_amm",
        first_seen_block=10,
    )
    session.add(lifecycle)
    session.flush()
    for number in (10, 11):
        session.add(
            SubnetPoolSnapshot(
                block_number=number,
                lifecycle_id=lifecycle.id,
                tao_reserve_rao=Decimal(1_000_000_000),
                alpha_reserve_rao=Decimal(2_000_000_000),
            )
        )
    session.add(CollectionCheckpoint(stream="live_blocks", last_block=11, last_hash="0x11", spec_version=492))
    session.flush()
    return lifecycle


def test_analytics_without_pools_stays_not_ready() -> None:
    engine, connection, transaction, session = _session()
    try:
        session.add(CollectionCheckpoint(stream="live_blocks", last_block=11, last_hash="0x11", spec_version=492))
        session.flush()
        result = publish_analytics(session)
        assert result.streams == ()
        client = TestClient(create_app(lambda: session, auth=None, close_sessions=False))
        page = client.get("/dashboard")
        assert page.status_code == 503
        assert "not_ready" in page.text
        transaction.rollback()
    finally:
        connection.close()
        engine.dispose()


def test_analytics_publish_makes_the_dashboard_ready() -> None:
    engine, connection, transaction, session = _session()
    try:
        _facts(session, timedelta(minutes=5))
        result = publish_analytics(session)
        assert result.overviews >= 1
        assert result.snapshots == 1
        assert OVERVIEW_STREAM in result.streams
        assert ANALYSIS_STREAM in result.streams
        overview = session.get(CollectionCheckpoint, OVERVIEW_STREAM)
        assert overview is not None and overview.last_block == 11
        ingestion = session.get(CollectionCheckpoint, "live_blocks")
        assert ingestion is not None and ingestion.last_block == 11
        client = TestClient(create_app(lambda: session, auth=None, close_sessions=False))
        page = client.get("/dashboard")
        assert page.status_code == 200
        assert "not_ready" not in page.text
        assert "coverage_gap" in page.text
        backtests = client.get("/btbs")
        assert backtests.status_code == 200
        transaction.rollback()
    finally:
        connection.close()
        engine.dispose()


def test_strategies_without_ingestion_store_nothing() -> None:
    engine, connection, transaction, session = _session()
    try:
        assert publish_strategies(session, research_registry()).stored == 0
        assert session.get(StrategyCheckpoint, CONSUMER) is None
        client = TestClient(create_app(lambda: session, auth=None, close_sessions=False))
        page = client.get("/btss")
        assert page.status_code == 503
        transaction.rollback()
    finally:
        connection.close()
        engine.dispose()


def test_strategies_publish_blocks_a_missing_history_and_keeps_execution_off() -> None:
    engine, connection, transaction, session = _session()
    try:
        lifecycle = _facts(session, timedelta(minutes=5))
        stored = publish_strategies(session, research_registry(), WHEN).stored
        assert stored > 0
        checkpoint = session.get(StrategyCheckpoint, CONSUMER)
        assert checkpoint is not None and checkpoint.watermark_block == 11
        rows = list(session.scalars(select(StrategySignal)))
        assert rows
        assert all(row.execution_enabled is False for row in rows)
        assert all(row.validation_status == "UNVALIDATED" for row in rows)
        assert any(row.action == "HOLD" for row in rows)
        assert any(row.action == "BLOCKED" for row in rows)
        client = TestClient(create_app(lambda: session, auth=None, close_sessions=False))
        page = client.get("/btss")
        assert page.status_code == 200
        assert "not_ready" not in page.text
        assert lifecycle.netuid == 901
        transaction.rollback()
    finally:
        connection.close()
        engine.dispose()
