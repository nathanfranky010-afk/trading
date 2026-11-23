"""Record a selection decision for each bound hypothesis. A stored return is not read."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.backtesting.promotion import review
from app.core.errors import ConfigError
from app.database.models.btbs import ResearchApproval, ResearchDataset, ResearchHypothesis, StrategyCandidate

RULE_VERSION = "m13-candidate-v1"
_RUNTIME = "runtime-quote-v1"


def record(
    session: Session,
    dataset: ResearchDataset,
    operator: str,
    observed_at: datetime,
) -> tuple[StrategyCandidate, ...]:
    """Store one candidate per bound hypothesis. Selection follows an approved review only."""
    if dataset.status != "accepted":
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
) -> StrategyCandidate:
    existing = session.scalar(
        select(StrategyCandidate).where(
            StrategyCandidate.dataset_id == dataset.id,
            StrategyCandidate.hypothesis_id == hypothesis.id,
            StrategyCandidate.rule_version == RULE_VERSION,
        )
    )
    if existing is not None:
        return existing
    approval = _approval(session, dataset, hypothesis, operator, observed_at)
    runtime_ok = hypothesis.execution_assumption.startswith(_RUNTIME)
    selected = (
        approval is not None
        and approval.state == "approved"
        and not approval.execution_enabled
        and runtime_ok
    )
    checks = list(approval.checks) if approval is not None else [
        {"name": "feature_availability", "passed": False, "evidence": hypothesis.blocked_reason}
    ]
    if not runtime_ok:
        checks.append({"name": "runtime_assumption", "passed": False, "evidence": "runtime-quote-v1 is not the stored assumption"})
    row = StrategyCandidate(
        dataset_id=dataset.id,
        hypothesis_id=hypothesis.id,
        approval_id=None if approval is None else approval.id,
        hypothesis_name=hypothesis.name,
        rule_version=RULE_VERSION,
        strategy_version=hypothesis.strategy_version,
        config_hash=hypothesis.config_hash,
        dataset_checksum=dataset.checksum,
        operator=operator,
        decision="selected" if selected else "rejected",
        reason=_reason(hypothesis, approval, runtime_ok),
        checks=checks,
        ranked_by_return=False,
        recorded_at=observed_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def _approval(
    session: Session,
    dataset: ResearchDataset,
    hypothesis: ResearchHypothesis,
    operator: str,
    observed_at: datetime,
) -> ResearchApproval | None:
    if hypothesis.state != "ready":
        return None
    return review(session, dataset, hypothesis, operator, observed_at)


def _reason(hypothesis: ResearchHypothesis, approval: ResearchApproval | None, runtime_ok: bool) -> str:
    if hypothesis.state != "ready":
        return str(hypothesis.blocked_reason)
    failed = [str(item["evidence"]) for item in approval.checks if not item["passed"]] if approval is not None else []
    if not runtime_ok:
        failed.append("runtime-quote-v1 is not the stored assumption")
    if failed:
        return "; ".join(failed)
    return "the eight checks passed and the stored return was not read"
