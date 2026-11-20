"""The weight identity holds. A missing factor excludes the row and does not rescale weights."""

from __future__ import annotations

import os
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.analytics.scoring import FACTORS, SCORE_VERSION, assign_ranks, percentiles, score_rows, store_scores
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


def test_percentile_with_ties() -> None:
    assert percentiles({1: Decimal(10), 2: Decimal(20), 3: Decimal(20), 4: Decimal(40)}) == {
        1: Decimal(0),
        2: Decimal(50),
        3: Decimal(50),
        4: Decimal(100),
    }
    assert percentiles({7: Decimal(-1), 9: Decimal(5)}) == {7: Decimal(0), 9: Decimal(100)}
    with pytest.raises(ValueError):
        percentiles({1: Decimal(1)})


def test_percentile_is_bounded_and_ignores_outlier_size() -> None:
    small = percentiles({1: Decimal(1), 2: Decimal(2), 3: Decimal(3)})
    extreme = percentiles({1: Decimal(1), 2: Decimal(2), 3: Decimal(10) ** 30})
    assert small == extreme
    hundred_zeros = {key: Decimal(0) for key in range(100)} | {100 + key: Decimal(key + 1) for key in range(28)}
    tied = percentiles(hundred_zeros)
    assert tied[0] == Decimal(100) * Decimal("49.5") / Decimal(127)
    assert all(Decimal(0) <= value <= Decimal(100) for value in tied.values())


def test_documented_weighted_example() -> None:
    factors = {
        "capital_flow": Decimal(80),
        "price_momentum": Decimal(60),
        "whale_behavior": Decimal(50),
        "trading_volume": Decimal(40),
        "liquidity": Decimal(70),
        "subnet_fundamentals": Decimal(30),
        "market_regime": Decimal(100),
    }
    row, components = score_rows(1, 10, factors, WEIGHTS, market_kind="alpha_amm", version=SCORE_VERSION)
    assert row.score == Decimal("60.5")
    assert row.score_version == "btas-score-pctrank-v1"
    factors["whale_behavior"] = None
    missing, parts = score_rows(1, 10, factors, WEIGHTS, market_kind="alpha_amm", version=SCORE_VERSION)
    assert missing.score is None and missing.excluded_reason == "missing:whale_behavior"
    assert len(parts) == 7 and sum(1 for part in parts if part.factor_score is None) == 1


def test_a_failed_gate_excludes_before_missing_factors() -> None:
    row, components = score_rows(
        1, 10, _factors(None), WEIGHTS, market_kind="alpha_amm", gate="stale_spot", evidence={"liquidity": {"raw": "5"}}
    )
    assert row.score is None and row.excluded_reason == "stale_spot"
    assert next(part for part in components if part.factor == "liquidity").evidence == {"raw": "5"}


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
