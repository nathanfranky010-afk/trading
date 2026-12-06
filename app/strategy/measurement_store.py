"""Read and append rotation measurements. A stored row is not rewritten."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics.scoring import SCORE_VERSION
from app.database.models import LiquidityEstimate, OpportunityScore, SubnetCorrelation, TechnicalIndicator
from app.database.models.btas import RotationMeasurement
from app.strategy.measurements import (
    ROTATION_VERSION,
    RSI_PARAMETERS,
    StoredQuote,
    derived_pairs,
    reference_size_rao,
    rotation_inputs,
    technical_factor,
)


def remember_rotation(
    session: Session,
    lifecycle_ids: list[int],
    block: int,
    size_tao: Decimal,
) -> dict[int, tuple[int | None, int | None, int | None, Decimal | None]]:
    """Compute from quotes and scores at or before `block`, then keep the first stored row."""
    if not lifecycle_ids:
        return {}
    size = reference_size_rao(size_tao)
    quotes = _quotes(session, lifecycle_ids, block)
    scores = _scores(session, lifecycle_ids, block)
    out: dict[int, tuple[int | None, int | None, int | None, Decimal | None]] = {}
    for lifecycle_id in lifecycle_ids:
        existing = session.get(RotationMeasurement, (lifecycle_id, block, ROTATION_VERSION))
        if existing is not None:
            out[lifecycle_id] = _row_values(existing)
            continue
        fresh = rotation_inputs(
            quotes.get(lifecycle_id, ()), block=block, reference_rao=size, score=scores.get(lifecycle_id)
        )
        if any(item is not None for item in fresh):
            session.add(
                RotationMeasurement(
                    lifecycle_id=lifecycle_id,
                    as_of_block=block,
                    model_version=ROTATION_VERSION,
                    entry_cost_rao=fresh[0],
                    exit_cost_rao=fresh[1],
                    advantage_rao=fresh[2],
                    risk_penalty=fresh[3],
                )
            )
        out[lifecycle_id] = fresh
    return out


def technical_by_lifecycle(session: Session, lifecycle_ids: list[int], block: int) -> dict[int, Decimal | None]:
    """Latest stored 5-minute RSI at or before the pin. The value stays on the 0–100 scale."""
    if not lifecycle_ids:
        return {}
    rows = session.scalars(
        select(TechnicalIndicator).where(
            TechnicalIndicator.lifecycle_id.in_(lifecycle_ids),
            TechnicalIndicator.indicator == "rsi",
            TechnicalIndicator.interval == "5m",
            TechnicalIndicator.parameter_set == RSI_PARAMETERS,
            TechnicalIndicator.as_of_block.is_not(None),
            TechnicalIndicator.as_of_block <= block,
        )
    ).all()
    latest: dict[int, TechnicalIndicator] = {}
    for row in rows:
        if row.as_of_block is None:
            continue
        seen = latest.get(row.lifecycle_id)
        if seen is None or (row.as_of_block, row.bucket_start) >= (seen.as_of_block, seen.bucket_start):
            latest[row.lifecycle_id] = row
    return {lifecycle_id: technical_factor(row.value) for lifecycle_id, row in latest.items()}


def correlation_pairs(
    session: Session,
    block: int,
    *,
    minimum: Decimal,
    min_observations: int,
    limit: int,
) -> tuple[tuple[int, int], ...]:
    rows = session.scalars(
        select(SubnetCorrelation).where(
            SubnetCorrelation.as_of_block <= block,
            SubnetCorrelation.method == "pearson",
            SubnetCorrelation.basis == "alpha_tao",
            SubnetCorrelation.window == "24h",
        )
    ).all()
    packed = tuple(
        (row.lifecycle_a, row.lifecycle_b, int(row.as_of_block), row.coefficient, row.observations) for row in rows
    )
    return derived_pairs(packed, block=block, minimum=minimum, min_observations=min_observations, limit=limit)


def _quotes(session: Session, lifecycle_ids: list[int], block: int) -> dict[int, tuple[StoredQuote, ...]]:
    grouped: dict[int, list[StoredQuote]] = {}
    rows = session.scalars(
        select(LiquidityEstimate).where(
            LiquidityEstimate.lifecycle_id.in_(lifecycle_ids),
            LiquidityEstimate.block_number <= block,
            LiquidityEstimate.stale.is_(False),
            LiquidityEstimate.direction.in_(("tao_to_alpha", "alpha_to_tao")),
        )
    ).all()
    for row in rows:
        grouped.setdefault(row.lifecycle_id, []).append(
            StoredQuote(
                int(row.block_number),
                row.direction,
                int(row.size_rao),
                _whole(row.output_rao),
                _whole(row.slippage_rao),
                row.price_impact,
                bool(row.stale),
            )
        )
    return {lifecycle_id: tuple(items) for lifecycle_id, items in grouped.items()}


def _scores(session: Session, lifecycle_ids: list[int], block: int) -> dict[int, Decimal | None]:
    rows = session.scalars(
        select(OpportunityScore).where(
            OpportunityScore.lifecycle_id.in_(lifecycle_ids),
            OpportunityScore.as_of_block <= block,
            OpportunityScore.score_version == SCORE_VERSION,
        )
    ).all()
    latest: dict[int, OpportunityScore] = {}
    for row in rows:
        seen = latest.get(row.lifecycle_id)
        if seen is None or row.as_of_block >= seen.as_of_block:
            latest[row.lifecycle_id] = row
    return {lifecycle_id: row.score for lifecycle_id, row in latest.items()}


def _row_values(row: RotationMeasurement) -> tuple[int | None, int | None, int | None, Decimal | None]:
    return (
        _whole(row.entry_cost_rao),
        _whole(row.exit_cost_rao),
        _whole(row.advantage_rao),
        row.risk_penalty,
    )


def _whole(value: Decimal | None) -> int | None:
    if value is None:
        return None
    number = Decimal(value)
    integral = number.to_integral_value()
    if integral != number:
        return None
    return int(integral)
