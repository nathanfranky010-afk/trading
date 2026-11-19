"""Anomaly scores. A missing price does not become a z-score row."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config.settings import AnomalySettings
from app.database.models import DataQualityIssue, MarketAnomaly

DETECTOR = "return_shock"
MAD_SCALE = Decimal("1.4826")


@dataclass(frozen=True)
class Score:
    method: str
    observed_value: Decimal
    threshold: Decimal
    severity: str
    parameters: dict


def percent_change(current: Decimal | None, previous: Decimal | None) -> Decimal | None:
    """Change against the previous close. NULL when either close is missing or the base is 0."""
    if current is None or previous is None or previous == 0:
        return None
    return (current - previous) / previous


def volume_ratio(current: Decimal | None, history: list[Decimal | None]) -> Decimal | None:
    """Current volume divided by the median of the observed history."""
    if current is None or any(point is None for point in history):
        return None
    if not history:
        return None
    median = _median([point for point in history if point is not None])
    if median == 0:
        return None
    return current / median


def mad_score(values: list[Decimal | None], *, min_points: int) -> Decimal | None:
    """`(x - median) / (1.4826 * MAD)`. NULL when the window is short, incomplete, or MAD is 0."""
    if len(values) < min_points or any(point is None for point in values):
        return None
    observed = [point for point in values if point is not None]
    center = _median(observed)
    deviations = [abs(point - center) for point in observed]
    mad = _median(deviations)
    if mad == 0:
        return None
    return (observed[-1] - center) / (MAD_SCALE * mad)


def zscore(values: list[Decimal | None], *, min_points: int) -> Decimal | None:
    """`(x - mean) / population std`. NULL when the window is short, incomplete, or std is 0."""
    if len(values) < min_points or any(point is None for point in values):
        return None
    observed = [point for point in values if point is not None]
    mean = sum(observed, Decimal(0)) / Decimal(len(observed))
    variance = sum((point - mean) ** 2 for point in observed) / Decimal(len(observed))
    if variance == 0:
        return None
    return (observed[-1] - mean) / variance.sqrt()


def score_return(values: list[Decimal | None], settings: AnomalySettings) -> Score | None:
    """Open a return-shock score only when a complete window crosses the configured |z| band."""
    if any(point is None for point in values):
        return None
    score = zscore(values, min_points=settings.min_points)
    if score is None or abs(score) < settings.z_high:
        return None
    severity = "critical" if abs(score) >= settings.z_critical else "high"
    return Score(
        method="zscore",
        observed_value=score,
        threshold=settings.z_high,
        severity=severity,
        parameters={
            "min_points": settings.min_points,
            "z_high": str(settings.z_high),
            "z_critical": str(settings.z_critical),
            "std": "population",
            "cooldown_buckets": settings.cooldown_buckets,
        },
    )


def record_return(
    session: Session,
    *,
    lifecycle_id: int,
    bucket_start: datetime,
    values: list[Decimal | None],
    settings: AnomalySettings,
    opened_at: datetime,
) -> str:
    """Write one open anomaly, or a data-quality issue when a price is missing."""
    if any(point is None for point in values):
        session.add(
            DataQualityIssue(
                block_number=None,
                object_type="market_anomalies",
                object_key={"lifecycle_id": lifecycle_id, "detector": DETECTOR},
                issue_code="missing_price",
                severity="high",
                raw={"points": len(values)},
                status="quarantined",
                detail="return shock window contains a NULL price",
            )
        )
        session.flush()
        return "missing_price"
    score = score_return(values, settings)
    if score is None:
        return "suppressed"
    if _cooling(session, lifecycle_id, bucket_start, score.method, settings):
        return "duplicate"
    session.add(
        MarketAnomaly(
            detector=DETECTOR,
            lifecycle_id=lifecycle_id,
            bucket_start=bucket_start,
            method=score.method,
            parameters=score.parameters,
            observed_value=score.observed_value,
            threshold=score.threshold,
            severity=score.severity,
            opened_at=opened_at,
            evidence={"points": len(values)},
            status="open",
        )
    )
    session.flush()
    return "opened"


def _cooling(
    session: Session,
    lifecycle_id: int,
    bucket_start: datetime,
    method: str,
    settings: AnomalySettings,
) -> bool:
    rows = session.scalars(
        select(MarketAnomaly).where(
            MarketAnomaly.detector == DETECTOR,
            MarketAnomaly.lifecycle_id == lifecycle_id,
            MarketAnomaly.method == method,
            MarketAnomaly.status == "open",
        )
    ).all()
    span = timedelta(minutes=5 * settings.cooldown_buckets)
    for row in rows:
        if row.bucket_start == bucket_start or abs(row.bucket_start - bucket_start) <= span:
            return True
    return False


def _median(values: list[Decimal]) -> Decimal:
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2 == 1:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2
