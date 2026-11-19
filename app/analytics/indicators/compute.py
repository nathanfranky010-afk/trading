"""SMA and VWAP from stored closes. Indicators without a formula stay NULL."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from app.analytics.market import WINDOW_SECONDS
from app.database.models import TechnicalIndicator

UNDEFINED = (
    "ema",
    "rsi",
    "macd",
    "bollinger_mid",
    "bollinger_upper",
    "bollinger_lower",
    "atr",
)


@dataclass(frozen=True)
class ClosePoint:
    block_number: int
    block_time: datetime
    close_rao: int | None
    vwap_tao_rao: int | None = None
    vwap_alpha_rao: int | None = None


def sma(closes: list[int | None], length: int) -> Decimal | None:
    """Arithmetic mean of the last `length` closes. NULL before warm-up or on a NULL close."""
    if length < 1 or len(closes) < length:
        return None
    window = closes[-length:]
    if any(value is None for value in window):
        return None
    return sum(Decimal(value) for value in window) / Decimal(length)


def vwap(tao_rao: int | None, alpha_rao: int | None) -> Decimal | None:
    """Execution VWAP. NULL when either side is missing or alpha is zero."""
    if tao_rao is None or alpha_rao is None or alpha_rao == 0:
        return None
    return Decimal(tao_rao) / Decimal(alpha_rao)


def indicator_rows(
    lifecycle_id: int,
    interval: str,
    points: list[ClosePoint],
    *,
    as_of_block: int,
    as_of_time: datetime,
    sma_length: int,
) -> list[TechnicalIndicator]:
    """One row set per finished bucket. Later blocks and open buckets are left out."""
    duration = WINDOW_SECONDS[interval]
    usable = [
        point
        for point in points
        if point.block_number <= as_of_block and _bucket_closed(point.block_time, as_of_time, duration)
    ]
    usable.sort(key=lambda point: (point.block_time, point.block_number))
    rows: list[TechnicalIndicator] = []
    closes: list[int | None] = []
    for point in usable:
        closes.append(point.close_rao)
        bucket = _bucket_start(point.block_time, duration)
        ready = sma(closes, sma_length)
        rows.append(_row(lifecycle_id, interval, bucket, "sma", {"length": sma_length}, ready))
        traded = vwap(point.vwap_tao_rao, point.vwap_alpha_rao)
        rows.append(_row(lifecycle_id, interval, bucket, "vwap", {}, traded))
        for name in UNDEFINED:
            rows.append(_row(lifecycle_id, interval, bucket, name, {}, None))
    return rows


def store_indicators(session: Session, rows: list[TechnicalIndicator]) -> None:
    for row in rows:
        key = (row.lifecycle_id, row.interval, row.bucket_start, row.indicator, row.parameter_set)
        current = session.get(TechnicalIndicator, key)
        if current is None:
            session.add(row)
            continue
        current.value = row.value
        current.inputs_ready = row.inputs_ready


def _bucket_start(moment: datetime, duration: int) -> datetime:
    epoch = int(moment.timestamp())
    start = epoch - (epoch % duration)
    return datetime.fromtimestamp(start, tz=moment.tzinfo)


def _bucket_closed(moment: datetime, as_of_time: datetime, duration: int) -> bool:
    start = _bucket_start(moment, duration)
    return start + timedelta(seconds=duration) <= as_of_time


def _row(
    lifecycle_id: int,
    interval: str,
    bucket: datetime,
    indicator: str,
    parameters: dict,
    value: Decimal | None,
) -> TechnicalIndicator:
    return TechnicalIndicator(
        lifecycle_id=lifecycle_id,
        interval=interval,
        bucket_start=bucket,
        indicator=indicator,
        parameter_set=json.dumps(parameters, sort_keys=True, separators=(",", ":")),
        value=value,
        inputs_ready=value is not None,
    )
