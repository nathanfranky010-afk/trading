"""Incidents from stored alerts. Recording does not open the chain or restart a worker."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConfigError
from app.database.models import OperationalIncident
from app.database.models.btes import ExecutionCheckpoint
from app.database.models.btrs import RiskViolation
from app.monitoring.health import evaluate
from app.monitoring.status import _latest

_OPEN = ("open", "acknowledged")
_ACTIONS = {
    "live_heartbeat_missing": "Read the stored live sample. Collection was not restarted.",
    "live_heartbeat_stale": "Read the stored live sample age. Collection was not restarted.",
    "checkpoint_stalled": "Read the live checkpoint time. The checkpoint was not moved.",
    "lag": "Read the stored lag. No block was fetched.",
    "chain_disconnected": "Read the stored chain flag. No connection was opened.",
    "runtime_unsupported": "Keep the unsupported block unparsed.",
    "job_blocked": "Read the blocked collection job. It was not resumed.",
    "database_down": "Read the database probe error. No second database was opened.",
    "disk_low": "Read the stored free-space figure.",
    "emergency_halt": "Leave the dry-run halt in place.",
    "risk_violation": "Read the stored risk violation. The decision was not changed.",
    "strategy_failed": "Read the stored strategy error. The pass was not rerun.",
    "execution_enabled": "Keep execution disabled.",
    "analytics_checkpoint_behind": "Read the stored evidence. Nothing was restarted.",
}


@dataclass(frozen=True)
class Draft:
    name: str
    severity: str
    evidence: str
    action: str


def collect(session: Session, now: datetime) -> list[Draft]:
    """Alerts already computed from stored rows, plus halt, risk, and strategy failures."""
    drafts = [_from_alert(alert.name, alert.detail) for alert in evaluate(session, now=now, disk_free_bytes=None)]
    point = session.get(ExecutionCheckpoint, 1)
    if point is not None and point.halted:
        drafts.append(_from_alert("emergency_halt", "The dry-run checkpoint is halted."))
    for violation in session.scalars(select(RiskViolation).order_by(RiskViolation.id)).all():
        drafts.append(_from_alert("risk_violation", violation.reason))
    sample = _latest(session, "strategies")
    if sample is not None and sample.last_error and sample.last_error.startswith("processing_failed"):
        drafts.append(_from_alert("strategy_failed", sample.last_error))
    return drafts


def record(session: Session, drafts: list[Draft], now: datetime) -> int:
    """Insert a new open row only when that cause is not already open or suppressed."""
    opened = 0
    for draft in drafts:
        if draft.severity not in {"warning", "critical"}:
            raise ConfigError("severity")
        if _suppressed(session, draft.name, now):
            continue
        existing = session.scalars(
            select(OperationalIncident).where(
                OperationalIncident.name == draft.name,
                OperationalIncident.evidence == draft.evidence,
                OperationalIncident.state.in_(_OPEN),
            )
        ).first()
        if existing is not None:
            existing.observed_at = now
            continue
        session.add(
            OperationalIncident(
                name=draft.name,
                severity=draft.severity,
                evidence=draft.evidence,
                action=draft.action,
                state="open",
                first_observed_at=now,
                observed_at=now,
                acknowledged_at=None,
                resolved_at=None,
                suppressed_until=None,
                execution_enabled=False,
            )
        )
        opened += 1
    session.flush()
    return opened


def acknowledge(session: Session, incident_id: int, now: datetime) -> OperationalIncident:
    row = _require(session, incident_id)
    if row.state != "open":
        raise ConfigError("acknowledge")
    row.state = "acknowledged"
    row.acknowledged_at = now
    row.observed_at = now
    session.flush()
    return row


def resolve(session: Session, incident_id: int, now: datetime) -> OperationalIncident:
    row = _require(session, incident_id)
    if row.state not in _OPEN:
        raise ConfigError("resolve")
    row.state = "resolved"
    row.resolved_at = now
    row.observed_at = now
    session.flush()
    return row


def suppress(session: Session, name: str, until: datetime, now: datetime) -> int:
    """Hold a cause through `until`. An open row stays one row and becomes suppressed."""
    if until <= now:
        raise ConfigError("suppress")
    rows = session.scalars(select(OperationalIncident).where(OperationalIncident.name == name, OperationalIncident.state.in_(_OPEN))).all()
    for row in rows:
        row.state = "suppressed"
        row.suppressed_until = until
        row.observed_at = now
    if not rows:
        session.add(
            OperationalIncident(
                name=name,
                severity="warning",
                evidence=name,
                action=_ACTIONS.get(name, "Read the stored evidence. Nothing was restarted."),
                state="suppressed",
                first_observed_at=now,
                observed_at=now,
                acknowledged_at=None,
                resolved_at=None,
                suppressed_until=until,
                execution_enabled=False,
            )
        )
    session.flush()
    return len(rows)


def _from_alert(name: str, evidence: str) -> Draft:
    critical = name in {"database_down", "runtime_unsupported", "strategy_failed", "execution_enabled", "risk_violation"}
    return Draft(name, "critical" if critical else "warning", evidence, _ACTIONS.get(name, "Read the stored evidence. Nothing was restarted."))


def _suppressed(session: Session, name: str, now: datetime) -> bool:
    row = session.scalars(
        select(OperationalIncident).where(
            OperationalIncident.name == name,
            OperationalIncident.state == "suppressed",
            OperationalIncident.suppressed_until > now,
        )
    ).first()
    return row is not None


def _require(session: Session, incident_id: int) -> OperationalIncident:
    row = session.get(OperationalIncident, incident_id)
    if row is None:
        raise ConfigError("missing_incident")
    return row
