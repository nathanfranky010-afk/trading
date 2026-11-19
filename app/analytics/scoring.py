"""Weighted research score. Inputs are already 0–100 factor scores. Raw measurements are not scaled here."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy.orm import Session

from app.database.models import OpportunityScore, ScoreComponent

SCORE_VERSION = "btas-score-identity-v1"
FACTORS = (
    "capital_flow",
    "price_momentum",
    "whale_behavior",
    "trading_volume",
    "liquidity",
    "subnet_fundamentals",
    "market_regime",
)


def score_rows(
    lifecycle_id: int,
    as_of_block: int,
    factors: dict[str, Decimal | None],
    weights: dict[str, int],
    *,
    market_kind: str,
) -> tuple[OpportunityScore, list[ScoreComponent]]:
    """score = sum(weight_pct × factor_score) / 100. A missing factor excludes the row."""
    missing = [name for name in FACTORS if factors.get(name) is None]
    present = [name for name in FACTORS if name not in missing]
    for name in present:
        value = factors[name]
        if value is None or value < 0 or value > 100:
            raise ValueError(f"{name} factor score must be between 0 and 100")
    components = [
        ScoreComponent(
            lifecycle_id=lifecycle_id,
            as_of_block=as_of_block,
            score_version=SCORE_VERSION,
            factor=name,
            weight_pct=Decimal(weights[name]),
            factor_score=factors.get(name),
            contribution=None if factors.get(name) is None else Decimal(weights[name]) * factors[name] / Decimal(100),
        )
        for name in FACTORS
    ]
    if market_kind != "alpha_amm":
        reason = "not_alpha_amm"
        total = None
    elif missing:
        reason = "missing:" + ",".join(missing)
        total = None
    else:
        reason = None
        total = sum((component.contribution for component in components), Decimal(0))
    row = OpportunityScore(
        lifecycle_id=lifecycle_id,
        as_of_block=as_of_block,
        score_version=SCORE_VERSION,
        score=total,
        excluded_reason=reason,
        rank=None,
        coverage={"present": present, "missing": missing},
    )
    return row, components


def assign_ranks(rows: list[OpportunityScore]) -> None:
    """Highest score is rank 1. Ties break by lifecycle id. Excluded rows stay unranked."""
    ranked = sorted(
        (row for row in rows if row.score is not None),
        key=lambda row: (-row.score, row.lifecycle_id),
    )
    for index, row in enumerate(ranked, start=1):
        row.rank = index
    for row in rows:
        if row.score is None:
            row.rank = None


def store_scores(session: Session, row: OpportunityScore, components: list[ScoreComponent]) -> None:
    key = (row.lifecycle_id, row.as_of_block, row.score_version)
    current = session.get(OpportunityScore, key)
    if current is None:
        session.add(row)
        session.flush()
        session.add_all(components)
        return
    current.score = row.score
    current.excluded_reason = row.excluded_reason
    current.rank = row.rank
    current.coverage = row.coverage
    for component in components:
        stored = session.get(
            ScoreComponent,
            (component.lifecycle_id, component.as_of_block, component.score_version, component.factor),
        )
        if stored is None:
            session.add(component)
            continue
        stored.weight_pct = component.weight_pct
        stored.factor_score = component.factor_score
        stored.contribution = component.contribution
