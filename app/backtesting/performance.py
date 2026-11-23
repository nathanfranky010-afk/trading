"""Evaluate a frozen baseline against the paper journal. An empty journal stays insufficient."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.backtesting.metrics import measure
from app.backtesting.robustness import NOTE, describe
from app.core.errors import ConfigError
from app.database.models.btbs import MonitoringBaseline, MonitoringEvaluation, ResearchDataset
from app.database.models.btps import PaperEntry

RULE_VERSION = "m14-performance-v1"


def evaluate(
    session: Session,
    dataset: ResearchDataset,
    operator: str,
    observed_at: datetime,
    *,
    risk_free_per_period: object = None,
) -> tuple[MonitoringEvaluation, ...]:
    """Store one evaluation per baseline. A missing return stays empty."""
    if risk_free_per_period is not None:
        raise ConfigError("risk-free rate")
    if dataset.status != "accepted":
        raise ConfigError("rejected dataset")
    if not operator.strip():
        raise ConfigError("operator")
    baselines = list(
        session.scalars(
            select(MonitoringBaseline)
            .where(MonitoringBaseline.dataset_id == dataset.id)
            .order_by(MonitoringBaseline.hypothesis_name)
        )
    )
    if not baselines:
        raise ConfigError("baseline")
    return tuple(_one(session, baseline, operator.strip(), observed_at) for baseline in baselines)


def _one(
    session: Session,
    baseline: MonitoringBaseline,
    operator: str,
    observed_at: datetime,
) -> MonitoringEvaluation:
    if baseline.execution_enabled:
        raise ConfigError("baseline")
    existing = session.scalar(select(MonitoringEvaluation).where(MonitoringEvaluation.baseline_id == baseline.id))
    if existing is not None:
        return existing
    journal = int(session.scalar(select(func.count()).select_from(PaperEntry)) or 0)
    if journal != 0 or baseline.journal_entries != 0:
        raise ConfigError("journal")
    report = measure(())
    if any(
        value is not None
        for value in (
            report.net_pnl_tao_rao,
            report.max_drawdown_tao_rao,
            report.volatility,
            report.sharpe,
            report.sortino,
            report.fees_tao_rao,
            report.turnover,
        )
    ):
        raise ConfigError("performance")
    sample = describe((), initial_tao_rao=0, extra_fee_tao_rao=None, trades=(), reserve_tao_rao=None)
    if sample.note != NOTE or sample.closed_trades != 0:
        raise ConfigError("performance")
    row = MonitoringEvaluation(
        baseline_id=baseline.id,
        rule_version=RULE_VERSION,
        status="INSUFFICIENT_DATA",
        reason="no paper journal is stored",
        closed_trades=0,
        journal_entries=0,
        net_pnl_rao=None,
        realized_pnl_rao=None,
        unrealized_pnl_rao=None,
        max_drawdown_rao=None,
        volatility=None,
        sharpe=None,
        sortino=None,
        fees_rao=None,
        turnover=None,
        note=sample.note,
        operator=operator,
        evaluated_at=observed_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row
