"""Record lifecycle events. PAPER_ACTIVE is not assigned, and a suspension is not reopened."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConfigError
from app.database.models.btbs import MonitoringAction, MonitoringLifecycle, ResearchDataset, ResearchHypothesis

RULE_VERSION = "m14-lifecycle-v1"
_NEXT = {
    "CANDIDATE": {"SUSPENDED", "WATCH", "RETIRED"},
    "WATCH": {"REDUCED", "SUSPENDED", "RETIRED"},
    "REDUCED": {"SUSPENDED", "RETIRED"},
    "PAPER_ACTIVE": {"WATCH", "REDUCED", "SUSPENDED", "RETIRED"},
    "SUSPENDED": set(),
    "RETIRED": set(),
}


def place(session: Session, dataset: ResearchDataset, operator: str, observed_at: datetime) -> tuple[MonitoringLifecycle, ...]:
    """Store CANDIDATE for each bound hypothesis. A block action does not open a paper strategy."""
    action = _action(session, dataset, operator)
    names = list(
        session.scalars(
            select(ResearchHypothesis.name)
            .where(ResearchHypothesis.dataset_id == dataset.id)
            .order_by(ResearchHypothesis.name)
        )
    )
    if not names:
        raise ConfigError("hypothesis")
    return tuple(_candidate(session, dataset, name, action, operator.strip(), observed_at) for name in names)


def suspend(session: Session, dataset: ResearchDataset, hypothesis_name: str, operator: str, observed_at: datetime) -> MonitoringLifecycle:
    """Append SUSPENDED. A repeated call returns the stored event."""
    action = _action(session, dataset, operator)
    current = _latest(session, dataset, hypothesis_name)
    if current is None:
        raise ConfigError("lifecycle")
    if current.state == "SUSPENDED":
        return current
    if "SUSPENDED" not in _NEXT[current.state]:
        raise ConfigError("transition")
    return _event(session, dataset, hypothesis_name, "SUSPENDED", "monitoring block", action, operator.strip(), observed_at)


def reactivate(session: Session, dataset: ResearchDataset, hypothesis_name: str) -> MonitoringLifecycle:
    """Reactivation is refused. This phase grants no authorization."""
    del session, dataset, hypothesis_name
    raise ConfigError("approval")


def open_position(session: Session, dataset: ResearchDataset, hypothesis_name: str) -> None:
    """A suspended strategy opens no paper account."""
    current = _latest(session, dataset, hypothesis_name)
    if current is not None and current.state == "SUSPENDED":
        raise ConfigError("suspended")
    raise ConfigError("lifecycle")


def _action(session: Session, dataset: ResearchDataset, operator: str) -> MonitoringAction:
    if dataset.status != "accepted":
        raise ConfigError("rejected dataset")
    if not operator.strip():
        raise ConfigError("operator")
    action = session.scalar(select(MonitoringAction).where(MonitoringAction.dataset_id == dataset.id))
    if action is None or action.action != "block" or action.execution_enabled:
        raise ConfigError("action")
    return action


def _candidate(
    session: Session,
    dataset: ResearchDataset,
    name: str,
    action: MonitoringAction,
    operator: str,
    observed_at: datetime,
) -> MonitoringLifecycle:
    existing = session.scalar(
        select(MonitoringLifecycle).where(
            MonitoringLifecycle.dataset_id == dataset.id,
            MonitoringLifecycle.hypothesis_name == name,
            MonitoringLifecycle.rule_version == RULE_VERSION,
            MonitoringLifecycle.state == "CANDIDATE",
        )
    )
    if existing is not None:
        return existing
    return _event(session, dataset, name, "CANDIDATE", "no paper account is open", action, operator, observed_at)


def _event(
    session: Session,
    dataset: ResearchDataset,
    name: str,
    state: str,
    reason: str,
    action: MonitoringAction,
    operator: str,
    observed_at: datetime,
) -> MonitoringLifecycle:
    row = MonitoringLifecycle(
        dataset_id=dataset.id,
        hypothesis_name=name,
        rule_version=RULE_VERSION,
        state=state,
        reason=reason,
        action_id=action.id,
        operator=operator,
        occurred_at=observed_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def _latest(session: Session, dataset: ResearchDataset, name: str) -> MonitoringLifecycle | None:
    return session.scalar(
        select(MonitoringLifecycle)
        .where(
            MonitoringLifecycle.dataset_id == dataset.id,
            MonitoringLifecycle.hypothesis_name == name,
            MonitoringLifecycle.rule_version == RULE_VERSION,
        )
        .order_by(MonitoringLifecycle.id.desc())
        .limit(1)
    )
