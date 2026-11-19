"""Impact is the runtime slippage divided by size. Root adds no quote."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.analytics.liquidity import RuntimeQuote, estimate_rows, price_impact, store_estimates
from app.database.models import LiquidityEstimate, SubnetLifecycle

WHEN = datetime(2026, 11, 19, tzinfo=timezone.utc)
SIZE = 10_000
SLIPPAGE = 2_000


def _quotes() -> dict[tuple[str, int], RuntimeQuote | None]:
    return {
        ("tao_to_alpha", SIZE): RuntimeQuote(output_rao=50, fee_rao=7, tao_slippage_rao=SLIPPAGE),
        ("alpha_to_tao", SIZE): RuntimeQuote(output_rao=40, fee_rao=7, tao_slippage_rao=SLIPPAGE),
        ("tao_to_alpha", 1): None,
    }


def test_impact_uses_the_runtime_slippage() -> None:
    assert price_impact(SLIPPAGE, SIZE) == Decimal(SLIPPAGE) / Decimal(SIZE)
    rows = estimate_rows(1, 100, _quotes(), market_kind="alpha_amm", quoted_at=WHEN)
    assert len(rows) == 2
    assert rows[0].output_rao == Decimal(50)
    assert rows[0].price_impact == Decimal("0.2")
    assert all(row.round_trip_cost is None for row in rows)
    assert estimate_rows(1, 100, _quotes(), market_kind="root") == []
    assert estimate_rows(1, 100, {}, market_kind="alpha_amm") == []


def test_a_thin_reserve_does_not_become_zero_impact() -> None:
    rows = estimate_rows(
        1,
        100,
        {("tao_to_alpha", SIZE): RuntimeQuote(50, 7, SLIPPAGE)},
        market_kind="alpha_amm",
        reserve_rao=10,
        thin_reserve_rao=11,
    )
    assert rows[0].output_rao == Decimal(50)
    assert rows[0].price_impact is None


def test_quote_row_stores_once() -> None:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            session = Session(bind=connection)
            lifecycle = SubnetLifecycle(
                netuid=204,
                registered_at_block=1,
                mechanism=1,
                market_kind="alpha_amm",
                first_seen_block=1,
            )
            session.add(lifecycle)
            session.flush()
            rows = estimate_rows(
                lifecycle.id,
                100,
                {("tao_to_alpha", SIZE): RuntimeQuote(50, 7, SLIPPAGE)},
                market_kind="alpha_amm",
                snapshot_time=WHEN,
                quoted_at=WHEN + timedelta(seconds=10),
                freshness=timedelta(seconds=5),
            )
            assert rows[0].stale is True
            store_estimates(session, rows)
            store_estimates(session, rows)
            session.flush()
            stored = session.scalars(
                select(LiquidityEstimate).where(LiquidityEstimate.lifecycle_id == lifecycle.id)
            ).all()
            assert len(stored) == 1
            assert stored[0].price_impact == Decimal("0.2")
            transaction.rollback()
    finally:
        engine.dispose()
