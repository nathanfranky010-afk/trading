"""Record why research improvement is blocked. This does not search a holdout."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ConfigError
from app.database.models.btbs import BacktestValidationFold, ResearchComparison, ResearchDataset, ResearchImprovement
from app.database.models.btrs import RiskDecision

RULE_VERSION = "m17-research-v1"


def record_improvement(session: Session, operator: str, recorded_at: datetime) -> ResearchImprovement:
    """Store the missing out-of-sample P&L, fee rate, and approving decision. A second call returns the row."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(ResearchImprovement).where(ResearchImprovement.rule_version == RULE_VERSION))
    if existing is not None:
        return existing
    accepted = int(
        session.scalar(select(func.count()).select_from(ResearchDataset).where(ResearchDataset.status == "accepted")) or 0
    )
    folds = session.scalars(select(BacktestValidationFold)).all()
    pnl_rows = sum(1 for fold in folds if (fold.parameters or {}).get("test_pnl_tao_rao") is not None)
    fees = int(
        session.scalar(select(func.count()).select_from(ResearchComparison).where(ResearchComparison.fee_rate.is_not(None)))
        or 0
    )
    approvals = int(
        session.scalar(select(func.count()).select_from(RiskDecision).where(RiskDecision.verdict == "APPROVE")) or 0
    )
    row = ResearchImprovement(
        rule_version=RULE_VERSION,
        status="blocked",
        accepted_datasets=accepted,
        test_pnl_rows=pnl_rows,
        test_pnl_rao=None,
        fee_rates=fees,
        approving_decisions=approvals,
        cross_subnet=False,
        holdout_searched=False,
        evidence=(
            f"accepted datasets {accepted}; test P&L rows {pnl_rows}; fee rates {fees}; "
            f"approving decisions {approvals}; holdout not searched; cross_subnet false"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row
