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
    bucket_pairs,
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


def test_known_pearson_and_spearman_values() -> None:
    pairs = [(Decimal(x), Decimal(y)) for x, y in zip([1, 2, 3, 4, 5], [2, 4, 5, 4, 5])]
    assert abs(pearson(pairs, 5) - Decimal("0.7745966692")) < Decimal("1e-10")
    assert abs(spearman(pairs, 5) - Decimal("0.7378647874")) < Decimal("1e-10")


def test_gates_record_their_reason() -> None:
    returns = [(Decimal(i % 3) - 1, Decimal((i * 7) % 5) - 2) for i in range(230)]
    passed = correlation_row(1, 2, returns, method="spearman", basis="alpha_tao", window="24h", as_of_block=9, min_observations=230, min_active=58)
    assert passed.coefficient is not None and passed.evidence["reason"] is None
    short = correlation_row(1, 2, returns[:229], method="spearman", basis="alpha_tao", window="24h", as_of_block=9, min_observations=230, min_active=58)
    assert short.coefficient is None and short.evidence["reason"] == "below_min_observations"
    sparse = [(Decimal(1) if i < 57 else Decimal(0), y) for i, (_, y) in enumerate(returns)]
    inactive = correlation_row(1, 2, sparse, method="pearson", basis="alpha_tao", window="24h", as_of_block=9, min_observations=230, min_active=58)
    assert inactive.coefficient is None and inactive.evidence["reason"] == "inactive_price"
    assert inactive.evidence["active_a"] == 57
    flat = [(Decimal(1), y) for _, y in returns]
    constant = correlation_row(1, 2, flat, method="pearson", basis="alpha_tao", window="24h", as_of_block=9, min_observations=230, min_active=0)
    assert constant.coefficient is None and constant.evidence["reason"] == "zero_variance"


def test_swapped_inputs_store_the_same_canonical_row() -> None:
    returns = [(Decimal(1), Decimal(0)), (Decimal(2), Decimal(5)), (Decimal(3), Decimal(4))]
    forward = correlation_row(3, 8, returns, method="pearson", basis="alpha_tao", window="24h", as_of_block=9, min_observations=3, min_active=3)
    backward = correlation_row(
        8, 3, [(y, x) for x, y in returns], method="pearson", basis="alpha_tao", window="24h", as_of_block=9, min_observations=3, min_active=3
    )
    assert (forward.lifecycle_a, forward.lifecycle_b) == (backward.lifecycle_a, backward.lifecycle_b) == (3, 8)
    assert forward.coefficient == backward.coefficient
    assert forward.evidence == backward.evidence
    assert forward.evidence["active_b"] == 2 and forward.coefficient is None


def test_bucket_pairs_drop_nulls_and_align_by_time() -> None:
    from datetime import datetime, timedelta, timezone

    start = datetime(2026, 11, 20, tzinfo=timezone.utc)
    left = {start: Decimal(1), start + timedelta(minutes=5): None, start + timedelta(minutes=10): Decimal(3)}
    right = {start: Decimal(2), start + timedelta(minutes=5): Decimal(9), start + timedelta(minutes=15): Decimal(4)}
    assert bucket_pairs(left, right) == [(Decimal(1), Decimal(2))]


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
            regime = regime_row("subnet", first.id, 3, label="sideways", volatility_label=None, evidence={"rule": 6})
            assert store_regime(session, regime) is True
            session.flush()
            again = regime_row("subnet", first.id, 3, label="sideways", volatility_label=None, evidence={"rule": 6})
            assert store_regime(session, again) is False
            session.flush()
            stored = session.scalars(
                select(SubnetCorrelation).where(SubnetCorrelation.lifecycle_a == row.lifecycle_a)
            ).all()
            regimes = session.scalars(select(MarketRegime).where(MarketRegime.lifecycle_id == first.id)).all()
            assert len(stored) == 1
            assert stored[0].evidence["reason"] is None
            assert len(regimes) == 1 and regimes[0].model_version == "btas-regime-v2"
            transaction.rollback()
    finally:
        engine.dispose()
