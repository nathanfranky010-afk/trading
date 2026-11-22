"""Anomaly scores. A missing price does not become a z-score row."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config.settings import AnomalySettings
from app.database.models import DataQualityIssue, MarketAnomaly, MarketCandle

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


def prior_zscore(
    values: list[Decimal | None],
    *,
    min_points: int,
    min_active: int = 0,
    min_std: Decimal | None = None,
) -> Decimal | None:
    """The last value against the `min_points` values before it: `(x - mean_prior) / population std_prior`.

    The current value is outside its own baseline, so |z| has no sqrt(n - 1) ceiling. NULL when the window is
    short or incomplete, std is 0, std is below `min_std`, or fewer than `min_active` baseline values are non-zero.
    """
    if len(values) < min_points + 1 or any(point is None for point in values):
        return None
    observed = [point for point in values if point is not None]
    current = observed[-1]
    prior = observed[-1 - min_points : -1]
    if sum(1 for point in prior if point != 0) < min_active:
        return None
    mean = sum(prior, Decimal(0)) / Decimal(len(prior))
    variance = sum((point - mean) ** 2 for point in prior) / Decimal(len(prior))
    if variance == 0:
        return None
    deviation = variance.sqrt()
    if min_std is not None and deviation < min_std:
        return None
    return (current - mean) / deviation


def score_return(values: list[Decimal | None], settings: AnomalySettings) -> Score | None:
    """Open a return-shock score only when a complete window crosses the configured |z| band.

    `values` is the `min_points` prior returns followed by the return being scored.
    """
    if any(point is None for point in values):
        return None
    score = prior_zscore(
        values,
        min_points=settings.min_points,
        min_active=settings.min_active_returns,
        min_std=settings.min_return_std,
    )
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
            "baseline": "prior",
            "min_active_returns": settings.min_active_returns,
            "z_high": str(settings.z_high),
            "z_critical": str(settings.z_critical),
            "std": "population",
            "min_return_std": str(settings.min_return_std),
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
            evidence={"points": len(values), "return": str(values[-1])},
            status="open",
        )
    )
    session.flush()
    return "opened"


def close_window_stats(closes: list[int]) -> tuple[Decimal, Decimal, Decimal] | None:
    """`(return, prior population std, prior z)` for 32 successive closes.

    The scored return is outside the 30-close baseline. NULL when a step has a zero base or the
    baseline deviation is zero.
    """
    if len(closes) != 32:
        return None
    returns: list[Decimal] = []
    for before, after in zip(closes, closes[1:]):
        change = percent_change(Decimal(after), Decimal(before))
        if change is None:
            return None
        returns.append(change)
    current = returns[-1]
    prior = returns[:-1]
    mean = sum(prior, Decimal(0)) / Decimal(len(prior))
    variance = sum((point - mean) ** 2 for point in prior) / Decimal(len(prior))
    if variance == 0:
        return None
    deviation = variance.sqrt()
    return current, deviation, (current - mean) / deviation


def restabilize_open_returns(session: Session, settings: AnomalySettings) -> tuple[int, int]:
    """Re-score open return shocks from stored 5-minute spot closes.

    A row whose rebuilt window no longer clears the standard-deviation floor is marked superseded.
    A row that still scores keeps its new Z-score and gains the raw return. A window that cannot be
    rebuilt from stored closes is left open.
    """
    width = timedelta(minutes=5)
    kept = superseded = 0
    rows = session.scalars(
        select(MarketAnomaly).where(
            MarketAnomaly.detector == DETECTOR,
            MarketAnomaly.method == "zscore",
            MarketAnomaly.status == "open",
        )
    ).all()
    needed = settings.min_points + 2
    for row in rows:
        candles = list(
            reversed(
                session.scalars(
                    select(MarketCandle)
                    .where(
                        MarketCandle.lifecycle_id == row.lifecycle_id,
                        MarketCandle.candle_basis == "spot_state",
                        MarketCandle.interval == "5m",
                        MarketCandle.bucket_start <= row.bucket_start,
                    )
                    .order_by(MarketCandle.bucket_start.desc())
                    .limit(needed)
                ).all()
            )
        )
        returns: list[tuple[datetime, Decimal | None]] = []
        for before, after in zip(candles, candles[1:]):
            adjacent = after.bucket_start - before.bucket_start == width
            value = percent_change(after.close_price_rao, before.close_price_rao) if adjacent else None
            returns.append((after.bucket_start, value))
        if len(returns) < settings.min_points + 1 or returns[-1][0] != row.bucket_start:
            kept += 1
            continue
        window = [value for _, value in returns[-(settings.min_points + 1) :]]
        evidence = dict(row.evidence or {})
        evidence["points"] = len(window)
        evidence["return"] = None if window[-1] is None else str(window[-1])
        score = score_return(window, settings)
        if score is None:
            row.status = "superseded"
            row.evidence = evidence
            superseded += 1
            continue
        row.observed_value = score.observed_value
        row.severity = score.severity
        row.threshold = score.threshold
        row.parameters = score.parameters
        row.evidence = evidence
        kept += 1
    session.flush()
    return kept, superseded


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
