"""Record drift evidence. Fewer than two closed trades stay insufficient, and no risk row is written."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConfigError
from app.database.models.btbs import MonitoringBaseline, MonitoringDrift, MonitoringEvaluation, ResearchDataset

RULE_VERSION = "m14-drift-v1"
_REASON = "fewer than 2 closed trades; a stored loss is not drift"


def detect(session: Session, dataset: ResearchDataset, operator: str, observed_at: datetime) -> tuple[MonitoringDrift, ...]:
    """Store one reading per evaluation. This function does not call BTRS."""
    if dataset.status != "accepted":
        raise ConfigError("rejected dataset")
    if not operator.strip():
        raise ConfigError("operator")
    evaluations = list(
        session.scalars(
            select(MonitoringEvaluation)
            .join(MonitoringBaseline, MonitoringBaseline.id == MonitoringEvaluation.baseline_id)
            .where(MonitoringBaseline.dataset_id == dataset.id)
            .order_by(MonitoringBaseline.hypothesis_name)
        )
    )
    if not evaluations:
        raise ConfigError("evaluation")
    return tuple(_one(session, row, operator.strip(), observed_at) for row in evaluations)


def _one(session: Session, evaluation: MonitoringEvaluation, operator: str, observed_at: datetime) -> MonitoringDrift:
    if evaluation.execution_enabled:
        raise ConfigError("evaluation")
    existing = session.scalar(select(MonitoringDrift).where(MonitoringDrift.evaluation_id == evaluation.id))
    if existing is not None:
        return existing
    baseline = session.get(MonitoringBaseline, evaluation.baseline_id)
    if baseline is None or evaluation.closed_trades >= baseline.min_closed_trades:
        raise ConfigError("sample")
    row = MonitoringDrift(
        evaluation_id=evaluation.id,
        rule_version=RULE_VERSION,
        status="INSUFFICIENT_DATA",
        reason=_REASON,
        closed_trades=evaluation.closed_trades,
        methods=_methods(),
        risk_decision_id=None,
        operator=operator,
        detected_at=observed_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def _methods() -> list[dict[str, str]]:
    sample = "fewer than 2 closed trades"
    return [
        {"name": "rolling_comparison", "status": "INSUFFICIENT_DATA", "reason": sample},
        {"name": "cusum", "status": "unavailable", "reason": "no documented CUSUM formula"},
        {"name": "drawdown_rule", "status": "INSUFFICIENT_DATA", "reason": sample},
        {"name": "cost_adjusted", "status": "INSUFFICIENT_DATA", "reason": sample},
        {"name": "bootstrap", "status": "INSUFFICIENT_DATA", "reason": sample},
        {"name": "trade_distribution", "status": "INSUFFICIENT_DATA", "reason": sample},
    ]
