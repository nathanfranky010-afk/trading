"""Research score. `btas-score-pctrank-v1` turns raw measurements into 0–100 factor scores by cross-sectional
mid-rank percentile, then applies the weight identity. METHODS_PROPOSAL.md section 3."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy.orm import Session

from app.database.models import OpportunityScore, ScoreComponent

IDENTITY_VERSION = "btas-score-identity-v1"
SCORE_VERSION = "btas-score-pctrank-v1"
FACTORS = (
    "capital_flow",
    "price_momentum",
    "whale_behavior",
    "trading_volume",
    "liquidity",
    "subnet_fundamentals",
    "market_regime",
)
RANKED_FACTORS = FACTORS[:-1]
# Regime rows labelled uncertain for these reasons are a trend that did not resolve, which scores like any label.
AMBIGUOUS_REASONS = frozenset({"ambiguous_trend"})


def percentiles(values: dict[int, Decimal]) -> dict[int, Decimal]:
    """`100 * (rank - 1) / (N - 1)` with ascending average ranks for ties. Needs at least two values."""
    if len(values) < 2:
        raise ValueError("a percentile needs at least two values")
    ordered = sorted(values, key=lambda key: (values[key], key))
    ranks: dict[int, Decimal] = {}
    start = 0
    while start < len(ordered):
        stop = start
        while stop + 1 < len(ordered) and values[ordered[stop + 1]] == values[ordered[start]]:
            stop += 1
        average = Decimal(start + 1 + stop + 1) / 2
        for index in range(start, stop + 1):
            ranks[ordered[index]] = average
        start = stop + 1
    span = Decimal(len(values) - 1)
    return {key: Decimal(100) * (rank - 1) / span for key, rank in ranks.items()}


def regime_factor(label: str | None, reason: str | None, mapping: dict[str, int]) -> Decimal | None:
    """Fixed mapping of the subnet regime. Uncertain from missing or stale data stays NULL and excludes the score."""
    if label is None:
        return None
    if label == "uncertain":
        return Decimal(mapping["ambiguous"]) if reason in AMBIGUOUS_REASONS else None
    return Decimal(mapping[label])


def score_rows(
    lifecycle_id: int,
    as_of_block: int,
    factors: dict[str, Decimal | None],
    weights: dict[str, int],
    *,
    market_kind: str,
    gate: str | None = None,
    evidence: dict[str, dict] | None = None,
    version: str = IDENTITY_VERSION,
) -> tuple[OpportunityScore, list[ScoreComponent]]:
    """score = sum(weight_pct × factor_score) / 100. A failed gate or a missing factor excludes the row."""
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
            score_version=version,
            factor=name,
            weight_pct=Decimal(weights[name]),
            factor_score=factors.get(name),
            contribution=None if factors.get(name) is None else Decimal(weights[name]) * factors[name] / Decimal(100),
            evidence=None if evidence is None else evidence.get(name),
        )
        for name in FACTORS
    ]
    if market_kind != "alpha_amm":
        reason = "not_alpha_amm"
        total = None
    elif gate is not None:
        reason = gate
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
        score_version=version,
        score=total,
        excluded_reason=reason,
        rank=None,
        coverage={"present": present, "missing": missing},
    )
    return row, components


def _same_score(session: Session, current: OpportunityScore, row: OpportunityScore, components: list[ScoreComponent]) -> bool:
    if (current.score, current.excluded_reason, current.rank, current.coverage) != (
        row.score,
        row.excluded_reason,
        row.rank,
        row.coverage,
    ):
        return False
    for component in components:
        stored = session.get(
            ScoreComponent,
            (component.lifecycle_id, component.as_of_block, component.score_version, component.factor),
        )
        if stored is None:
            return False
        if (stored.weight_pct, stored.factor_score, stored.contribution, stored.evidence) != (
            component.weight_pct,
            component.factor_score,
            component.contribution,
            component.evidence,
        ):
            return False
    return True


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
    """Insert a score once. A repeat with the same values is a no-op.

    A different value does not update the stored row. `seal_stored_block` records
    the next publication revision and leaves the earlier row readable.
    """
    key = (row.lifecycle_id, row.as_of_block, row.score_version)
    current = session.get(OpportunityScore, key)
    if current is None:
        session.add(row)
        session.flush()
        session.add_all(components)
        return
    if _same_score(session, current, row, components):
        return
    from app.application.score_publication import component_dict, score_row_dict

    pending = session.info.setdefault("pending_score_replacements", [])
    pending.append((score_row_dict(row), [component_dict(component) for component in components]))
