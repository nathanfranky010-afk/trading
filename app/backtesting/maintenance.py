"""Renew a certification only from stored evidence. An empty expiry stays a failure."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.backtesting.certification import (
    certify_chain,
    certify_experiment,
    certify_freshness,
    certify_latency,
    certify_math,
    certify_recovery,
    certify_security,
    certify_trace,
    decide,
    register,
)
from app.core.errors import ConfigError
from app.database.models.btbs import CertificationRenewal
from app.database.models.btss import StrategyVersion

RULE_VERSION = "m17-renewal-v1"


def renew(session: Session, operator: str, renewed_at: datetime) -> CertificationRenewal:
    """Recompute the release decision and store a failed renewal. A second call returns that row."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(CertificationRenewal).where(CertificationRenewal.rule_version == RULE_VERSION))
    if existing is not None:
        return existing
    register(session, operator, renewed_at)
    certify_chain(session, operator, renewed_at)
    certify_math(session, operator, renewed_at)
    certify_trace(session, operator, renewed_at)
    certify_recovery(session, operator, renewed_at)
    certify_freshness(session, operator, renewed_at)
    certify_security(session, operator, renewed_at)
    certify_latency(session, operator, renewed_at)
    certify_experiment(session, operator, renewed_at)
    decision = decide(session, operator, renewed_at)
    if decision.state != "FAIL" or decision.expires_at is not None or decision.execution_enabled:
        raise ConfigError("renewal")
    hashes = list(session.scalars(select(StrategyVersion.code_hash)))
    code_status = "unverifiable" if not hashes or any(code_hash == "0" for code_hash in hashes) else "stored"
    row = CertificationRenewal(
        rule_version=RULE_VERSION,
        decision_id=decision.id,
        state="FAIL",
        code_hash_status=code_status,
        evidence=f"{decision.evidence}; code hash {code_status}",
        expires_at=None,
        operator=operator.strip(),
        renewed_at=renewed_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row
