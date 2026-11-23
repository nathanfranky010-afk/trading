"""Store one operational report. No recipient is invented and nothing is sent."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.backtesting.champion import RULE_VERSION as COMPARE_VERSION
from app.backtesting.improvement import RULE_VERSION as RESEARCH_VERSION
from app.backtesting.maintenance import RULE_VERSION as RENEWAL_VERSION
from app.backtesting.operations import RULE_VERSION as REVIEW_VERSION
from app.backtesting.promotion_request import RULE_VERSION as PROMOTION_VERSION
from app.backtesting.reliability import RULE_VERSION as RELIABILITY_VERSION
from app.backtesting.rollback import RULE_VERSION as ROLLBACK_VERSION
from app.backtesting.strategy_health import RULE_VERSION as HEALTH_VERSION
from app.core.errors import ConfigError
from app.database.models.btbs import (
    CertificationRenewal,
    ChampionComparison,
    OperationalReport,
    OperationalReview,
    OperationalRollback,
    PromotionRequest,
    ReliabilityReading,
    ResearchImprovement,
    StrategyHealth,
)

RULE_VERSION = "m17-report-v1"


def record_report(session: Session, operator: str, recorded_at: datetime) -> OperationalReport:
    """Store the current operational rows. Delivery stays not_sent."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(OperationalReport).where(OperationalReport.rule_version == RULE_VERSION))
    if existing is not None:
        return existing
    evidence = "; ".join(
        (
            _review(session),
            _renewal(session),
            _health(session),
            _research(session),
            _comparison(session),
            _promotion(session),
            _rollback(session),
            _reliability(session),
            "delivery not_sent",
        )
    )
    row = OperationalReport(
        rule_version=RULE_VERSION,
        delivery="not_sent",
        recipient=None,
        evidence=evidence,
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def _review(session: Session) -> str:
    row = session.scalar(select(OperationalReview).where(OperationalReview.rule_version == REVIEW_VERSION))
    if row is None:
        return "review absent"
    return f"review {row.btas_status}; lag {row.lag_blocks}"


def _renewal(session: Session) -> str:
    row = session.scalar(select(CertificationRenewal).where(CertificationRenewal.rule_version == RENEWAL_VERSION))
    if row is None:
        return "renewal absent"
    return f"renewal {row.state}"


def _health(session: Session) -> str:
    row = session.scalar(select(StrategyHealth).where(StrategyHealth.rule_version == HEALTH_VERSION))
    if row is None:
        return "health absent"
    return f"health {row.status}"


def _research(session: Session) -> str:
    row = session.scalar(select(ResearchImprovement).where(ResearchImprovement.rule_version == RESEARCH_VERSION))
    if row is None:
        return "research absent"
    return f"research {row.status}"


def _comparison(session: Session) -> str:
    row = session.scalar(select(ChampionComparison).where(ChampionComparison.rule_version == COMPARE_VERSION))
    if row is None:
        return "comparison absent"
    return f"comparison {row.state}"


def _promotion(session: Session) -> str:
    row = session.scalar(select(PromotionRequest).where(PromotionRequest.rule_version == PROMOTION_VERSION))
    if row is None:
        return "promotion absent"
    return f"promotion {row.state}"


def _rollback(session: Session) -> str:
    row = session.scalar(select(OperationalRollback).where(OperationalRollback.rule_version == ROLLBACK_VERSION))
    if row is None:
        return "rollback absent"
    return f"rollback {row.state}"


def _reliability(session: Session) -> str:
    row = session.scalar(select(ReliabilityReading).where(ReliabilityReading.rule_version == RELIABILITY_VERSION))
    if row is None:
        return "reliability absent"
    return f"reliability {row.recovery_time}; latency {row.latency_evidence}"
