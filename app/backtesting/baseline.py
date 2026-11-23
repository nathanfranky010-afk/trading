"""Freeze one baseline per bound hypothesis. A stored simulation P&L is not copied."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.backtesting.robustness import describe
from app.core.errors import ConfigError
from app.database.models.btbs import BacktestRun, BacktestValidationFold, MonitoringBaseline, ResearchDataset, ResearchHypothesis
from app.database.models.btps import PaperEntry

RULE_VERSION = "m14-baseline-v1"
MIN_CLOSED_TRADES = 2


def freeze(
    session: Session,
    dataset: ResearchDataset,
    operator: str,
    observed_at: datetime,
) -> tuple[MonitoringBaseline, ...]:
    """Store one immutable row per hypothesis. A repeat returns the stored rows."""
    if dataset.status != "accepted" or dataset.checkpoint_block is None or dataset.checkpoint_block != dataset.to_block:
        raise ConfigError("rejected dataset")
    if not operator.strip():
        raise ConfigError("operator")
    hypotheses = list(
        session.scalars(
            select(ResearchHypothesis)
            .where(ResearchHypothesis.dataset_id == dataset.id)
            .order_by(ResearchHypothesis.name)
        )
    )
    if not hypotheses:
        raise ConfigError("hypothesis")
    return tuple(_one(session, dataset, hypothesis, operator.strip(), observed_at) for hypothesis in hypotheses)


def _one(
    session: Session,
    dataset: ResearchDataset,
    hypothesis: ResearchHypothesis,
    operator: str,
    observed_at: datetime,
) -> MonitoringBaseline:
    existing = session.scalar(
        select(MonitoringBaseline).where(
            MonitoringBaseline.dataset_id == dataset.id,
            MonitoringBaseline.hypothesis_name == hypothesis.name,
            MonitoringBaseline.rule_version == RULE_VERSION,
        )
    )
    if existing is not None:
        return existing
    reference = _reference_pnl(session, hypothesis.name)
    sample = describe((), initial_tao_rao=0, extra_fee_tao_rao=None, trades=(), reserve_tao_rao=None)
    journal = int(session.scalar(select(func.count()).select_from(PaperEntry)) or 0)
    row = MonitoringBaseline(
        dataset_id=dataset.id,
        hypothesis_name=hypothesis.name,
        rule_version=RULE_VERSION,
        strategy_version=hypothesis.strategy_version,
        config_hash=hypothesis.config_hash,
        dataset_version=dataset.version,
        dataset_checksum=dataset.checksum,
        from_block=dataset.from_block,
        to_block=dataset.to_block,
        checkpoint_block=dataset.checkpoint_block,
        holdout_block=dataset.to_block,
        holdout_scored=False,
        parameters=dict(hypothesis.parameters),
        features=list(hypothesis.features),
        status="frozen" if reference is not None else "INSUFFICIENT_DATA",
        reason="a test segment stores a P&L" if reference is not None else "no test P&L is stored",
        reference_pnl_rao=reference,
        min_closed_trades=MIN_CLOSED_TRADES,
        journal_entries=journal,
        note=sample.note,
        operator=operator,
        frozen_at=observed_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def _reference_pnl(session: Session, name: str) -> int | None:
    """The stored test P&L, when every fold agrees. A simulation total is not read."""
    run_ids = list(session.scalars(select(BacktestRun.id).where(BacktestRun.strategy == name)))
    if not run_ids:
        return None
    values = {
        fold.parameters.get("test_pnl_tao_rao")
        for fold in session.scalars(select(BacktestValidationFold).where(BacktestValidationFold.run_id.in_(run_ids)))
        if fold.parameters.get("test_pnl_tao_rao") is not None
    }
    if len(values) != 1:
        return None
    return int(next(iter(values)))
