"""Attribute an experiment from its paper ledger. An empty ledger stores no performance."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.backtesting.metrics import measure
from app.backtesting.robustness import NOTE, describe
from app.core.errors import ConfigError
from app.database.models.btbs import ExperimentAttribution, PaperExperiment, PortfolioWeight

RULE_VERSION = "m13-attribution-v1"


def attribute(session: Session, experiment: PaperExperiment, operator: str, observed_at: datetime) -> ExperimentAttribution:
    """Store the empty-ledger result. A missing return stays empty, and Sharpe is not computed."""
    if experiment.execution_enabled or experiment.state != "not_opened" or experiment.paper_account_id is not None:
        raise ConfigError("experiment")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(
        select(ExperimentAttribution).where(ExperimentAttribution.experiment_id == experiment.id)
    )
    if existing is not None:
        return existing
    report = measure(())
    if report.net_pnl_tao_rao is not None or report.sharpe is not None or report.fees_tao_rao is not None:
        raise ConfigError("performance")
    sample = describe(
        (),
        initial_tao_rao=experiment.intended_capital_rao,
        extra_fee_tao_rao=None,
        trades=(),
        reserve_tao_rao=None,
    )
    if sample.note != NOTE or sample.closed_trades != 0:
        raise ConfigError("performance")
    cash = session.scalar(
        select(PortfolioWeight).where(
            PortfolioWeight.portfolio_id == experiment.portfolio_id,
            PortfolioWeight.name == "cash",
        )
    )
    if cash is None:
        raise ConfigError("weight")
    row = ExperimentAttribution(
        experiment_id=experiment.id,
        rule_version=RULE_VERSION,
        closed_trades=0,
        net_pnl_rao=None,
        realized_pnl_rao=None,
        unrealized_pnl_rao=None,
        total_return=None,
        max_drawdown_rao=None,
        sharpe=None,
        fees_rao=None,
        cash_basis_points=cash.basis_points,
        strategy_pnl={},
        note=sample.note,
        operator=operator.strip(),
        attributed_at=observed_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row
