"""Record which allocation methods the stored book can support. The holdout is not scored."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.backtesting.portfolio import shares
from app.core.errors import ConfigError
from app.database.models.btbs import AllocationMethod, PortfolioVersion, PortfolioWeight, ResearchDataset
from app.database.models.btrs import RiskPolicy

RULE_VERSION = "m13-allocation-v1"


def evaluate(
    session: Session,
    portfolio: PortfolioVersion,
    operator: str,
    observed_at: datetime,
    *,
    risk_free_per_period: object = None,
) -> tuple[AllocationMethod, ...]:
    """Store one row per method. Equal weight is applied only when it matches the stored book."""
    if risk_free_per_period is not None:
        raise ConfigError("risk-free rate")
    if portfolio.execution_enabled:
        raise ConfigError("portfolio")
    if not operator.strip():
        raise ConfigError("operator")
    existing = list(
        session.scalars(
            select(AllocationMethod)
            .where(AllocationMethod.portfolio_id == portfolio.id)
            .order_by(AllocationMethod.method)
        )
    )
    if existing:
        return tuple(existing)
    dataset = session.get(ResearchDataset, portfolio.dataset_id)
    if dataset is None or dataset.to_block != portfolio.checkpoint_block:
        raise ConfigError("holdout")
    _require_equal_weight(session, portfolio)
    rows = [
        _row(portfolio, dataset.to_block, operator.strip(), observed_at, method, status, reason)
        for method, status, reason in _methods(session, portfolio)
    ]
    session.add_all(rows)
    session.flush()
    return tuple(rows)


def _methods(session: Session, portfolio: PortfolioVersion) -> tuple[tuple[str, str, str], ...]:
    budgeted = int(
        session.scalar(
            select(func.count())
            .select_from(RiskPolicy)
            .where(RiskPolicy.risk_budget.is_not(None), RiskPolicy.stop_distance.is_not(None))
        )
        or 0
    )
    budget_reason = "r and d are unset" if budgeted == 0 else "a stored budget is not applied by this evaluation"
    return (
        ("equal_weight", "applied", "rotation shares match the stored weights"),
        ("risk_budget", "unavailable", budget_reason),
        ("volatility_adjusted", "unavailable", "btbs.risk_free_per_period is not set"),
        ("mean_variance", "unavailable", portfolio.covariance_reason),
        ("robust_covariance", "unavailable", portfolio.covariance_reason),
        ("liquidity_constrained", "unavailable", "no subnet weight is stored"),
    )


def _require_equal_weight(session: Session, portfolio: PortfolioVersion) -> None:
    stored = tuple(
        session.scalars(
            select(PortfolioWeight)
            .where(PortfolioWeight.portfolio_id == portfolio.id)
            .order_by(PortfolioWeight.name)
        )
    )
    actual = tuple((row.name, row.basis_points) for row in stored)
    expected = tuple(sorted(shares(tuple(portfolio.selected_names))))
    if actual != expected:
        raise ConfigError("weight")


def _row(
    portfolio: PortfolioVersion,
    holdout_block: int,
    operator: str,
    observed_at: datetime,
    method: str,
    status: str,
    reason: str,
) -> AllocationMethod:
    return AllocationMethod(
        portfolio_id=portfolio.id,
        rule_version=RULE_VERSION,
        method=method,
        status=status,
        reason=reason,
        holdout_block=holdout_block,
        holdout_scored=False,
        operator=operator,
        evaluated_at=observed_at,
        execution_enabled=False,
        result_is_performance=False,
    )
