"""SMA, VWAP, and the approved EMA, RSI, MACD, Bollinger, and ATR formulas.

A missing close or a bucket that is not the next 5-minute step resets the
indicator. Nothing is filled with zero. A value is None until its warm-up.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics.indicators.formulas import VERSION, atr, bollinger, ema, macd, rsi
from app.analytics.market import WINDOW_SECONDS
from app.database.models import Block, MarketCandle, SubnetLifecycle, TechnicalIndicator
from app.processing.candles import bucket_start

UNDEFINED = ()


@dataclass(frozen=True)
class ClosePoint:
    block_number: int
    block_time: datetime
    close_rao: int | None
    vwap_tao_rao: int | None = None
    vwap_alpha_rao: int | None = None
    high_rao: int | None = None
    low_rao: int | None = None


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
    version: str = VERSION,
    ema_lengths: tuple[int, ...] = (12, 26, 50),
    rsi_length: int = 14,
    macd_fast: int = 12,
    macd_slow: int = 26,
    macd_signal: int = 9,
    bollinger_length: int = 20,
    bollinger_stdev: Decimal = Decimal(2),
    atr_length: int = 14,
    emit_after: datetime | None = None,
) -> list[TechnicalIndicator]:
    """One row set per finished bucket. Later blocks and open buckets are left out."""
    duration = WINDOW_SECONDS[interval]
    usable = [
        point
        for point in points
        if point.block_number <= as_of_block and _bucket_closed(point.block_time, as_of_time, duration)
    ]
    usable.sort(key=lambda point: (point.block_time, point.block_number))
    closes, slots = _with_gaps([_decimal(point.close_rao) for point in usable], usable, duration)
    highs, _ = _with_gaps(
        [_decimal(point.high_rao if point.high_rao is not None else point.close_rao) for point in usable],
        usable,
        duration,
    )
    lows, _ = _with_gaps(
        [_decimal(point.low_rao if point.low_rao is not None else point.close_rao) for point in usable],
        usable,
        duration,
    )
    ema_by_length = {length: ema(closes, length) for length in ema_lengths}
    rsi_values = rsi(closes, rsi_length)
    macd_line, macd_signal_line, macd_histogram = macd(closes, macd_fast, macd_slow, macd_signal)
    bands = bollinger(closes, bollinger_length, bollinger_stdev)
    ranges = atr(highs, lows, closes, atr_length)
    rows: list[TechnicalIndicator] = []
    plain: list[int | None] = []
    for index, point in enumerate(usable):
        slot = slots[index]
        plain.append(point.close_rao)
        bucket = _bucket_start(point.block_time, duration)
        if emit_after is not None and bucket + timedelta(seconds=duration) <= emit_after:
            continue
        ready = sma(plain, sma_length)
        rows.append(_row(lifecycle_id, interval, bucket, "sma", {"length": sma_length}, ready, point.block_number, version))
        traded = vwap(point.vwap_tao_rao, point.vwap_alpha_rao)
        rows.append(_row(lifecycle_id, interval, bucket, "vwap", {}, traded, point.block_number, version))
        for length, series in ema_by_length.items():
            rows.append(
                _row(
                    lifecycle_id,
                    interval,
                    bucket,
                    "ema",
                    {"length": length, "version": version},
                    series[slot],
                    point.block_number,
                    version,
                )
            )
        rows.append(
            _row(
                lifecycle_id,
                interval,
                bucket,
                "rsi",
                {"length": rsi_length, "version": version},
                rsi_values[slot],
                point.block_number,
                version,
            )
        )
        macd_parameters = {"fast": macd_fast, "slow": macd_slow, "signal": macd_signal, "version": version}
        rows.append(_row(lifecycle_id, interval, bucket, "macd", macd_parameters, macd_line[slot], point.block_number, version))
        rows.append(
            _row(lifecycle_id, interval, bucket, "macd_signal", macd_parameters, macd_signal_line[slot], point.block_number, version)
        )
        rows.append(
            _row(
                lifecycle_id,
                interval,
                bucket,
                "macd_histogram",
                macd_parameters,
                macd_histogram[slot],
                point.block_number,
                version,
            )
        )
        band = bands[slot]
        band_parameters = {"length": bollinger_length, "stdev": str(bollinger_stdev), "version": version}
        rows.append(_row(lifecycle_id, interval, bucket, "bollinger_mid", band_parameters, None if band is None else band[0], point.block_number, version))
        rows.append(_row(lifecycle_id, interval, bucket, "bollinger_upper", band_parameters, None if band is None else band[1], point.block_number, version))
        rows.append(_row(lifecycle_id, interval, bucket, "bollinger_lower", band_parameters, None if band is None else band[2], point.block_number, version))
        rows.append(
            _row(
                lifecycle_id,
                interval,
                bucket,
                "atr",
                {"length": atr_length, "version": version},
                ranges[slot],
                point.block_number,
                version,
            )
        )
    return rows


def publish_spot_indicators(
    session: Session,
    *,
    version: str,
    interval: str,
    end: int,
    previous: int | None,
    incremental: bool = False,
    warmup_bars: int = 500,
    **formula,
) -> int:
    """Write 5-minute spot indicators for buckets that closed after `previous`. Reads stored candles only."""
    if incremental and previous is not None:
        return _publish_spot_indicators_incremental(
            session,
            version=version,
            interval=interval,
            end=end,
            previous=previous,
            warmup_bars=warmup_bars,
            **formula,
        )
    end_block = session.get(Block, end)
    if end_block is None:
        return 0
    width = timedelta(seconds=WINDOW_SECONDS[interval])
    previous_time = None if previous is None else session.get(Block, previous).block_time
    candles = session.scalars(
        select(MarketCandle)
        .where(
            MarketCandle.candle_basis == "spot_state",
            MarketCandle.interval == interval,
            MarketCandle.bucket_start <= end_block.block_time,
        )
        .order_by(MarketCandle.lifecycle_id, MarketCandle.bucket_start)
    ).all()
    close_block: dict[datetime, int] = {}
    for block in session.scalars(select(Block).where(Block.block_number <= end).order_by(Block.block_number)):
        start = bucket_start(block.block_time, interval)
        if start + width <= end_block.block_time:
            close_block[start] = block.block_number
    grouped: dict[int, list[MarketCandle]] = {}
    for candle in candles:
        if candle.bucket_start + width > end_block.block_time:
            continue
        grouped.setdefault(candle.lifecycle_id, []).append(candle)
    if not grouped:
        return 0
    stored = 0
    lifecycles = {
        row.id: row
        for row in session.scalars(select(SubnetLifecycle).where(SubnetLifecycle.id.in_(grouped)))
    }
    for lifecycle_id, series in grouped.items():
        if lifecycle_id not in lifecycles or lifecycles[lifecycle_id].market_kind != "alpha_amm":
            continue
        points = [
            ClosePoint(
                close_block.get(candle.bucket_start, end),
                candle.bucket_start,
                _int(candle.close_price_rao),
                high_rao=_int(candle.high_price_rao),
                low_rao=_int(candle.low_price_rao),
            )
            for candle in series
            if candle.bucket_start in close_block
        ]
        rows = [
            row
            for row in indicator_rows(
                lifecycle_id,
                interval,
                points,
                as_of_block=end,
                as_of_time=end_block.block_time,
                sma_length=formula.get("sma_length", 20),
                version=version,
                ema_lengths=tuple(formula["ema_lengths"]),
                rsi_length=formula["rsi_length"],
                macd_fast=formula["macd_fast"],
                macd_slow=formula["macd_slow"],
                macd_signal=formula["macd_signal"],
                bollinger_length=formula["bollinger_length"],
                bollinger_stdev=formula["bollinger_stdev"],
                atr_length=formula["atr_length"],
            )
            if previous_time is None or row.bucket_start + width > previous_time
        ]
        store_indicators(session, rows)
        stored += len(rows)
    return stored


def _publish_spot_indicators_incremental(
    session: Session,
    *,
    version: str,
    interval: str,
    end: int,
    previous: int,
    warmup_bars: int,
    **formula,
) -> int:
    """Write only newly closed buckets. Each subnet loads a bounded warm-up window of lean columns."""
    end_block = session.get(Block, end)
    if end_block is None:
        return 0
    duration = WINDOW_SECONDS[interval]
    width = timedelta(seconds=duration)
    previous_time = session.get(Block, previous).block_time
    first_new = _first_bucket_start_after(previous_time - width, duration)
    load_from = first_new - width * warmup_bars
    candles = session.execute(
        select(
            MarketCandle.lifecycle_id,
            MarketCandle.bucket_start,
            MarketCandle.close_price_rao,
            MarketCandle.high_price_rao,
            MarketCandle.low_price_rao,
        )
        .where(
            MarketCandle.candle_basis == "spot_state",
            MarketCandle.interval == interval,
            MarketCandle.bucket_start >= load_from,
            MarketCandle.bucket_start <= end_block.block_time,
        )
        .order_by(MarketCandle.lifecycle_id, MarketCandle.bucket_start)
    ).all()
    close_block: dict[datetime, int] = {}
    for block_number, block_time in session.execute(
        select(Block.block_number, Block.block_time)
        .where(Block.block_number <= end, Block.block_time >= load_from)
        .order_by(Block.block_number)
    ):
        start = bucket_start(block_time, interval)
        if start + width <= end_block.block_time:
            close_block[start] = block_number
    grouped: dict[int, list[tuple[datetime, Decimal | None, Decimal | None, Decimal | None]]] = {}
    for lifecycle_id, bucket, close, high, low in candles:
        if bucket + width > end_block.block_time:
            continue
        grouped.setdefault(lifecycle_id, []).append((bucket, close, high, low))
    if not grouped:
        return 0
    stored = 0
    lifecycles = {
        row.id: row
        for row in session.scalars(select(SubnetLifecycle).where(SubnetLifecycle.id.in_(grouped)))
    }
    for lifecycle_id, series in grouped.items():
        if lifecycle_id not in lifecycles or lifecycles[lifecycle_id].market_kind != "alpha_amm":
            continue
        points = [
            ClosePoint(
                close_block.get(bucket, end),
                bucket,
                _int(close),
                high_rao=_int(high),
                low_rao=_int(low),
            )
            for bucket, close, high, low in series
            if bucket in close_block
        ]
        rows = indicator_rows(
            lifecycle_id,
            interval,
            points,
            as_of_block=end,
            as_of_time=end_block.block_time,
            sma_length=formula.get("sma_length", 20),
            version=version,
            ema_lengths=tuple(formula["ema_lengths"]),
            rsi_length=formula["rsi_length"],
            macd_fast=formula["macd_fast"],
            macd_slow=formula["macd_slow"],
            macd_signal=formula["macd_signal"],
            bollinger_length=formula["bollinger_length"],
            bollinger_stdev=formula["bollinger_stdev"],
            atr_length=formula["atr_length"],
            emit_after=previous_time,
        )
        store_indicators_batch(session, rows)
        stored += len(rows)
    return stored


def store_indicators(session: Session, rows: list[TechnicalIndicator]) -> None:
    for row in rows:
        key = (row.lifecycle_id, row.interval, row.bucket_start, row.indicator, row.parameter_set)
        current = session.get(TechnicalIndicator, key)
        if current is None:
            session.add(row)
            continue
        current.value = row.value
        current.inputs_ready = row.inputs_ready
        current.as_of_block = row.as_of_block
        current.method_version = row.method_version


def store_indicators_batch(session: Session, rows: list[TechnicalIndicator]) -> None:
    """Same write semantics as `store_indicators`, with one lookup for the pass."""
    if not rows:
        return
    interval = rows[0].interval
    lifecycle_ids = {row.lifecycle_id for row in rows}
    buckets = {row.bucket_start for row in rows}
    current_rows = session.scalars(
        select(TechnicalIndicator).where(
            TechnicalIndicator.lifecycle_id.in_(lifecycle_ids),
            TechnicalIndicator.interval == interval,
            TechnicalIndicator.bucket_start.in_(buckets),
        )
    ).all()
    index = {
        (row.lifecycle_id, row.interval, row.bucket_start, row.indicator, row.parameter_set): row
        for row in current_rows
    }
    for row in rows:
        key = (row.lifecycle_id, row.interval, row.bucket_start, row.indicator, row.parameter_set)
        current = index.get(key)
        if current is None:
            current = session.identity_map.get(session.identity_key(TechnicalIndicator, key))
        if current is None:
            session.add(row)
            index[key] = row
            continue
        current.value = row.value
        current.inputs_ready = row.inputs_ready
        current.as_of_block = row.as_of_block
        current.method_version = row.method_version
        index[key] = current


def _first_bucket_start_after(moment: datetime, duration: int) -> datetime:
    start = _bucket_start(moment, duration)
    if start <= moment:
        return start + timedelta(seconds=duration)
    return start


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
    as_of_block: int,
    version: str,
) -> TechnicalIndicator:
    return TechnicalIndicator(
        lifecycle_id=lifecycle_id,
        interval=interval,
        bucket_start=bucket,
        indicator=indicator,
        parameter_set=json.dumps(parameters, sort_keys=True, separators=(",", ":")),
        value=value,
        inputs_ready=value is not None,
        as_of_block=as_of_block,
        method_version=version,
    )


def _decimal(value: int | None) -> Decimal | None:
    return None if value is None else Decimal(value)


def _int(value: Decimal | None) -> int | None:
    return None if value is None else int(value)


def _with_gaps(
    values: list[Decimal | None], points: list[ClosePoint], duration: int
) -> tuple[list[Decimal | None], list[int]]:
    """Insert a NULL between buckets that are not adjacent. The slot list maps each point onto the series."""
    series: list[Decimal | None] = []
    slots: list[int] = []
    previous: datetime | None = None
    for point, value in zip(points, values):
        start = _bucket_start(point.block_time, duration)
        if previous is not None and int((start - previous).total_seconds()) != duration:
            series.append(None)
        slots.append(len(series))
        series.append(value)
        previous = start
    return series, slots
