"""Pearson and Spearman on returns. An unset minimum publishes no coefficient."""

from __future__ import annotations

import os
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.analytics.correlation import (
    ReturnPoint,
    aligned,
    correlation_row,
    pearson,
    regime_row,
    spearman,
    store_correlation,
    store_regime,
)
from app.database.models import MarketRegime, SubnetCorrelation, SubnetLifecycle

UP = [ReturnPoint(1, Decimal(1)), ReturnPoint(2, Decimal(2)), ReturnPoint(3, Decimal(3))]
DOWN = [ReturnPoint(1, Decimal(3)), ReturnPoint(2, Decimal(2)), ReturnPoint(3, Decimal(1))]


def test_perfect_series_are_one_and_negative_one() -> None:
    positive = aligned(UP, UP, 3)
    negative = aligned(UP, DOWN, 3)
    assert pearson(positive, 3) == Decimal(1)
    assert spearman(positive, 3) == Decimal(1)
    assert pearson(negative, 3) == Decimal(-1)
    assert spearman(negative, 3) == Decimal(-1)
    assert pearson(positive, None) is None


def test_a_missing_return_is_not_zero_and_a_later_block_is_ignored() -> None:
    sparse = [
        ReturnPoint(1, Decimal(1)),
        ReturnPoint(2, None),
        ReturnPoint(3, Decimal(3)),
        ReturnPoint(4, Decimal(100)),
    ]
    other = [ReturnPoint(1, Decimal(1)), ReturnPoint(2, Decimal(9)), ReturnPoint(3, Decimal(3))]
    pairs = aligned(sparse, other, 3)
    assert pairs == [(Decimal(1), Decimal(1)), (Decimal(3), Decimal(3))]
    assert pearson(pairs, 3) is None
    later = aligned(
        UP + [ReturnPoint(4, Decimal(100))],
        UP + [ReturnPoint(4, Decimal(9))],
        3,
    )
    assert later == aligned(UP, UP, 3)


def test_regime_cites_the_missing_rule() -> None:
    row = regime_row("global", None, 10)
    assert row.label == "uncertain"
    assert row.evidence == {"rule": "none_configured"}
    subnet = regime_row("subnet", 1, 10)
    assert subnet.lifecycle_id == 1


def test_correlation_and_regime_store_once() -> None:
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
            first = SubnetLifecycle(netuid=205, registered_at_block=1, mechanism=1, market_kind="alpha_amm", first_seen_block=1)
            second = SubnetLifecycle(netuid=206, registered_at_block=1, mechanism=1, market_kind="alpha_amm", first_seen_block=1)
            session.add(first)
            session.add(second)
            session.flush()
            row = correlation_row(
                second.id,
                first.id,
                aligned(UP, UP, 3),
                method="pearson",
                basis="alpha_tao",
                window="5m",
                as_of_block=3,
                min_observations=3,
            )
            assert row.lifecycle_a < row.lifecycle_b
            assert row.coefficient == Decimal(1)
            store_correlation(session, row)
            store_correlation(session, row)
            store_regime(session, regime_row("global", None, 3))
            session.flush()
            stored = session.scalars(
                select(SubnetCorrelation).where(SubnetCorrelation.lifecycle_a == row.lifecycle_a)
            ).all()
            regimes = session.scalars(select(MarketRegime)).all()
            assert len(stored) == 1
            assert regimes[-1].evidence["rule"] == "none_configured"
            transaction.rollback()
    finally:
        engine.dispose()
