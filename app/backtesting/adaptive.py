"""Block a new entry through BTRS. r and d stay unset, and nothing is filled."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConfigError
from app.database.models.btbs import MonitoringAction, MonitoringQuality, ResearchDataset
from app.database.models.btss import StrategySignal
from app.risk.decision import Policy
from app.risk.paper import PaperBook, paper

RULE_VERSION = "m14-adaptive-v1"


def apply(session: Session, dataset: ResearchDataset, operator: str, observed_at: datetime) -> MonitoringAction:
    """Send one stored buy through the default policy. A rejection posts no paper fill."""
    if dataset.status != "accepted" or dataset.checkpoint_block is None:
        raise ConfigError("rejected dataset")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(
        select(MonitoringAction).where(
            MonitoringAction.dataset_id == dataset.id,
            MonitoringAction.rule_version == RULE_VERSION,
        )
    )
    if existing is not None:
        return existing
    quality = session.scalar(select(MonitoringQuality).where(MonitoringQuality.dataset_id == dataset.id))
    if quality is None or quality.status != "data_quality" or quality.execution_enabled:
        raise ConfigError("quality")
    signal = session.scalar(
        select(StrategySignal)
        .where(StrategySignal.as_of_block == dataset.checkpoint_block, StrategySignal.action == "BUY")
        .order_by(StrategySignal.signal_id)
        .limit(1)
    )
    if signal is None:
        raise ConfigError("signal")
    policy = Policy()
    if policy.risk_budget is not None or policy.stop_distance is not None:
        raise ConfigError("risk_budget")
    decision = paper(
        session,
        policy,
        signal.signal_id,
        PaperBook(
            evaluated_at=observed_at,
            requested_rao=None,
            equity_rao=None,
            cash_rao=None,
            held_alpha_rao=None,
            peak_equity_rao=None,
            returns=None,
        ),
        adjust_cash=False,
    )
    if decision.verdict != "REJECT" or decision.permitted_rao is not None or decision.execution_enabled:
        raise ConfigError("approval")
    row = MonitoringAction(
        dataset_id=dataset.id,
        rule_version=RULE_VERSION,
        action="block",
        reason="data quality blocks a new entry; r and d stay unset",
        policy_version=policy.version,
        decision_id=decision.decision_id,
        verdict=decision.verdict,
        btrs_reason=decision.reason,
        permitted_rao=None,
        risk_budget=None,
        stop_distance=None,
        operator=operator.strip(),
        decided_at=observed_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row
