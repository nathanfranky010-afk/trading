"""Hand check for one covered window. Longer windows stay unpublished."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from isolation import hide_committed
from app.analytics.market import (
    LifecycleView,
    MarketInputs,
    PoolPoint,
    closed_bucket,
    liquidity_tao_rao,
    overview_row,
    store_overview,
    store_subnet_rows,
    stored_overviews,
    subnet_rows,
)
from app.database.models import SubnetLifecycle

START = datetime(2026, 11, 19, tzinfo=timezone.utc)
RAO = 1_000_000_000


def _inputs(second_reserve: int | None) -> MarketInputs:
    pools = [
        PoolPoint(1000, START, 1, 3 * RAO, 10 * RAO, None),
        PoolPoint(1030, START + timedelta(seconds=360), 1, 99 * RAO, 10 * RAO, None),
        PoolPoint(1000, START, 2, second_reserve, 4 * RAO, None),
        PoolPoint(1030, START + timedelta(seconds=360), 2, second_reserve, 4 * RAO, None),
        PoolPoint(1030, START + timedelta(seconds=360), 9, 100 * RAO, None, 1 * RAO),
    ]
    return MarketInputs(
        lifecycles=(
            LifecycleView(1, 64, "alpha_amm", 900, 900),
            LifecycleView(2, 83, "alpha_amm", 910, 910),
            LifecycleView(9, 0, "root", 0, 0),
        ),
        pools=tuple(pools),
    )


def test_five_minute_liquidity_excludes_root() -> None:
    inputs = _inputs(7 * RAO)
    row = overview_row(inputs, "5m")
    assert row is not None
    assert row.bucket_start == START
    assert row.as_of_block == 1000
    assert row.liquidity_tao_rao == Decimal(10 * RAO)
    assert row.executed_volume_tao_rao is None
    assert row.tao_usd_return is None
    assert row.volatility is None
    assert row.concentration is None
    assert overview_row(inputs, "15m") is None
    assert overview_row(inputs, "1h") is None
    assert closed_bucket(START, START + timedelta(seconds=360), "15m") is None


def test_one_missing_reserve_makes_liquidity_null() -> None:
    inputs = _inputs(None)
    assert liquidity_tao_rao(inputs, 1030) is None
    row = overview_row(inputs, "5m")
    assert row is not None
    assert row.liquidity_tao_rao is None


def test_subnet_rows_skip_root_and_keep_null_spot() -> None:
    rows = subnet_rows(_inputs(7 * RAO), 1000)
    assert [row.lifecycle_id for row in rows] == [1, 2]
    assert rows[0].tao_reserve_rao == Decimal(3 * RAO)
    assert rows[0].spot_price_rao is None
    assert rows[0].executed_volume_tao_rao is None
    assert rows[0].age_blocks == 1000 - 900
    assert rows[0].fundamental_source is None


def test_rows_are_stored_once() -> None:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            hide_committed(connection, analytics=True)
            session = Session(bind=connection)
            created = []
            for netuid in (200, 201):
                row = SubnetLifecycle(
                    netuid=netuid,
                    registered_at_block=900,
                    mechanism=1,
                    market_kind="alpha_amm",
                    first_seen_block=900,
                )
                session.add(row)
                created.append(row)
            session.flush()
            later = START + timedelta(seconds=360)
            inputs = MarketInputs(
                lifecycles=tuple(
                    LifecycleView(row.id, row.netuid, "alpha_amm", 900, 900) for row in created
                ),
                pools=(
                    PoolPoint(1000, START, created[0].id, 3 * RAO, 10 * RAO, None),
                    PoolPoint(1000, START, created[1].id, 7 * RAO, 4 * RAO, None),
                    PoolPoint(1030, later, created[0].id, 3 * RAO, 10 * RAO, None),
                    PoolPoint(1030, later, created[1].id, 7 * RAO, 4 * RAO, None),
                ),
            )
            overview = overview_row(inputs, "5m")
            assert overview is not None
            store_overview(session, overview)
            store_overview(session, overview)
            store_subnet_rows(session, subnet_rows(inputs, overview.as_of_block))
            session.flush()
            assert len(stored_overviews(session)) == 1
            transaction.rollback()
    finally:
        engine.dispose()
