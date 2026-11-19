"""The weight identity holds. A missing factor excludes the row and does not rescale weights."""

from __future__ import annotations

import os
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.analytics.scoring import FACTORS, assign_ranks, score_rows, store_scores
from app.config.settings import BtasSettings
from app.database.models import OpportunityScore, ScoreComponent, SubnetLifecycle

WEIGHTS = BtasSettings().score_weights_pct


def _factors(value: Decimal | None) -> dict[str, Decimal | None]:
    return {name: value for name in FACTORS}


def test_full_weights_score_the_supplied_factors() -> None:
    factors = _factors(Decimal(0))
    factors["capital_flow"] = Decimal(100)
    row, components = score_rows(1, 10, factors, WEIGHTS, market_kind="alpha_amm")
    assert row.score == Decimal(25)
    assert row.excluded_reason is None
    assert sum(component.weight_pct for component in components) == Decimal(100)


def test_a_missing_factor_is_not_rescaled() -> None:
    factors = _factors(Decimal(100))
    factors["liquidity"] = None
    row, components = score_rows(1, 10, factors, WEIGHTS, market_kind="alpha_amm")
    assert row.score is None
    assert row.excluded_reason == "missing:liquidity"
    liquidity = next(component for component in components if component.factor == "liquidity")
    assert liquidity.weight_pct == Decimal(10)
    assert liquidity.contribution is None
    root, _ = score_rows(1, 10, factors, WEIGHTS, market_kind="root")
    assert root.score is None
    assert root.excluded_reason == "not_alpha_amm"


def test_ranks_follow_score_then_lifecycle() -> None:
    high, _ = score_rows(2, 10, _factors(Decimal(80)), WEIGHTS, market_kind="alpha_amm")
    low, _ = score_rows(1, 10, _factors(Decimal(20)), WEIGHTS, market_kind="alpha_amm")
    tied_a, _ = score_rows(4, 10, _factors(Decimal(50)), WEIGHTS, market_kind="alpha_amm")
    tied_b, _ = score_rows(3, 10, _factors(Decimal(50)), WEIGHTS, market_kind="alpha_amm")
    excluded, _ = score_rows(5, 10, _factors(None), WEIGHTS, market_kind="alpha_amm")
    assign_ranks([low, high, tied_b, tied_a, excluded])
    assert [high.rank, tied_b.rank, tied_a.rank, low.rank, excluded.rank] == [1, 2, 3, 4, None]


def test_score_row_stores_once() -> None:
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
                netuid=207,
                registered_at_block=1,
                mechanism=1,
                market_kind="alpha_amm",
                first_seen_block=1,
            )
            session.add(lifecycle)
            session.flush()
            row, components = score_rows(lifecycle.id, 10, _factors(Decimal(100)), WEIGHTS, market_kind="alpha_amm")
            assign_ranks([row])
            assert row.score == Decimal(100)
            store_scores(session, row, components)
            store_scores(session, row, components)
            session.flush()
            stored = session.scalars(
                select(OpportunityScore).where(OpportunityScore.lifecycle_id == lifecycle.id)
            ).all()
            parts = session.scalars(
                select(ScoreComponent).where(ScoreComponent.lifecycle_id == lifecycle.id)
            ).all()
            assert len(stored) == 1
            assert len(parts) == 7
            assert stored[0].rank == 1
            transaction.rollback()
    finally:
        engine.dispose()
