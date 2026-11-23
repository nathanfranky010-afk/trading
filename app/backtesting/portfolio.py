"""Virtual weights from stored candidates. A rejected set stays in cash."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.backtesting.candidates import RULE_VERSION
from app.core.errors import ConfigError
from app.database.models.btas import SubnetCorrelation
from app.database.models.btbs import PortfolioVersion, PortfolioWeight, ResearchDataset, StrategyCandidate
from app.risk.decision import MIN_CORRELATION_OBSERVATIONS

POLICY_VERSION = "m13-cash-v1"
BASIS_POINTS = 10_000


def shares(names: tuple[str, ...]) -> tuple[tuple[str, int], ...]:
    """One share for each selected name and one share for cash. The integer remainder stays in cash."""
    chosen = tuple(sorted(set(names)))
    if any(not name or name == "cash" for name in chosen):
        raise ConfigError("weight")
    if not chosen:
        return (("cash", BASIS_POINTS),)
    share = BASIS_POINTS // (len(chosen) + 1)
    if share < 1:
        raise ConfigError("weight")
    cash = BASIS_POINTS - share * len(chosen)
    return tuple((name, share) for name in chosen) + (("cash", cash),)


def construct(
    session: Session,
    dataset: ResearchDataset,
    initial_capital_rao: int,
    operator: str,
    observed_at: datetime,
) -> PortfolioVersion:
    """Store one book. No selected candidate leaves the whole capital in cash."""
    if dataset.status != "accepted" or dataset.checkpoint_block is None:
        raise ConfigError("rejected dataset")
    if initial_capital_rao < 1:
        raise ConfigError("capital")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(
        select(PortfolioVersion).where(
            PortfolioVersion.dataset_id == dataset.id,
            PortfolioVersion.policy_version == POLICY_VERSION,
            PortfolioVersion.initial_capital_rao == initial_capital_rao,
        )
    )
    if existing is not None:
        return existing
    candidates = list(
        session.scalars(
            select(StrategyCandidate)
            .where(
                StrategyCandidate.dataset_id == dataset.id,
                StrategyCandidate.rule_version == RULE_VERSION,
            )
            .order_by(StrategyCandidate.hypothesis_name)
        )
    )
    if not candidates:
        raise ConfigError("candidate")
    if any(row.execution_enabled for row in candidates):
        raise ConfigError("candidate")
    selected = tuple(row.hypothesis_name for row in candidates if row.decision == "selected")
    weights = _amounts(initial_capital_rao, shares(selected))
    if sum(points for _, points, _ in weights) != BASIS_POINTS:
        raise ConfigError("weight")
    if sum(amount for _, _, amount in weights) != initial_capital_rao:
        raise ConfigError("capital")
    correlation_rows = _correlation_rows(session, dataset.checkpoint_block)
    payload = {
        "candidates": [{"decision": row.decision, "name": row.hypothesis_name} for row in candidates],
        "capital": initial_capital_rao,
        "checkpoint": dataset.checkpoint_block,
        "dataset": dataset.checksum,
        "policy": POLICY_VERSION,
        "weights": [{"amount_rao": amount, "basis_points": points, "name": name} for name, points, amount in weights],
    }
    version = PortfolioVersion(
        dataset_id=dataset.id,
        policy_version=POLICY_VERSION,
        dataset_checksum=dataset.checksum,
        checkpoint_block=dataset.checkpoint_block,
        initial_capital_rao=initial_capital_rao,
        cash_rao=next(amount for name, _, amount in weights if name == "cash"),
        correlation_rows=correlation_rows,
        covariance_status="unavailable",
        covariance_reason=_covariance_reason(session, dataset.checkpoint_block, correlation_rows),
        liquidity_status="not_applied",
        selected_names=list(selected),
        checksum=_digest(payload),
        operator=operator.strip(),
        constructed_at=observed_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(version)
    session.flush()
    for name, points, amount in weights:
        session.add(
            PortfolioWeight(
                portfolio_id=version.id,
                name=name,
                kind="cash" if name == "cash" else "strategy",
                basis_points=points,
                amount_rao=amount,
            )
        )
    session.flush()
    return version


def _amounts(capital: int, weights: tuple[tuple[str, int], ...]) -> tuple[tuple[str, int, int], ...]:
    allocated = 0
    rows: list[tuple[str, int, int]] = []
    for name, points in weights:
        if name == "cash":
            continue
        amount = capital * points // BASIS_POINTS
        rows.append((name, points, amount))
        allocated += amount
    cash_points = next(points for name, points in weights if name == "cash")
    rows.append(("cash", cash_points, capital - allocated))
    return tuple(rows)


def _correlation_rows(session: Session, checkpoint: int) -> int:
    return int(
        session.scalar(
            select(func.count())
            .select_from(SubnetCorrelation)
            .where(SubnetCorrelation.as_of_block <= checkpoint)
        )
        or 0
    )


def _covariance_reason(session: Session, checkpoint: int, rows: int) -> str:
    if rows == 0:
        return "no correlation row is stored through the checkpoint"
    short = int(
        session.scalar(
            select(func.count())
            .select_from(SubnetCorrelation)
            .where(
                SubnetCorrelation.as_of_block <= checkpoint,
                or_(
                    SubnetCorrelation.observations.is_(None),
                    SubnetCorrelation.observations < MIN_CORRELATION_OBSERVATIONS,
                ),
            )
        )
        or 0
    )
    if short:
        return "a stored correlation has fewer than 30 observations"
    return "this policy does not estimate a covariance"


def _digest(payload: object) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode()
    return hashlib.sha256(encoded).hexdigest()
