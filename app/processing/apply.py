"""Persist classified trades, candles, and emission copies. The caller commits."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.database.models import (
    DataQualityIssue,
    MarketCandle,
    MarketTransaction,
    SubnetEmission,
)
from app.processing.candles import Candle, bucket_start, execution_candle, spot_candle
from app.processing.emissions import EmissionCopy
from app.processing.trades import FEE_RATE, ClassifiedTrade, FeeMismatch, classify_stake


def apply_stake_event(
    session: Session,
    *,
    block_number: int,
    event_index: int,
    lifecycle_id: int,
    event_name: str,
    attributes: list | tuple,
    market_kind: str,
    companion_events: set[str] | frozenset[str] = frozenset(),
    spot_price_rao: int | None = None,
    fee_rate: int = FEE_RATE,
    spec_version: int = 491,
) -> ClassifiedTrade | None:
    try:
        trade = classify_stake(
            event_name,
            attributes,
            market_kind=market_kind,
            companion_events=companion_events,
            fee_rate=fee_rate,
            spec_version=spec_version,
        )
    except FeeMismatch as exc:
        session.add(
            DataQualityIssue(
                block_number=block_number,
                object_type="market_transactions",
                object_key={"block_number": block_number, "event_index": event_index},
                issue_code="fee_identity",
                severity="high",
                raw={"event_name": event_name, "attributes": exc.attributes},
                status="quarantined",
                detail=exc.detail,
            )
        )
        session.flush()
        return None
    if trade is None:
        return None
    session.add(
        MarketTransaction(
            block_number=block_number,
            event_index=event_index,
            lifecycle_id=lifecycle_id,
            tx_type=trade.tx_type,
            coldkey=trade.coldkey,
            hotkey=trade.hotkey,
            tao_rao=Decimal(trade.tao_rao),
            alpha_rao=Decimal(trade.alpha_rao),
            fee_rao=Decimal(trade.fee_rao),
            tao_gross_rao=None if trade.tao_gross_rao is None else Decimal(trade.tao_gross_rao),
            alpha_gross_rao=None if trade.alpha_gross_rao is None else Decimal(trade.alpha_gross_rao),
            fee_asset=trade.fee_asset,
            formula_version=trade.formula_version,
            spot_price_rao=None if spot_price_rao is None else Decimal(spot_price_rao),
        )
    )
    session.flush()
    return trade


def apply_candles(
    session: Session,
    *,
    lifecycle_id: int,
    when: datetime,
    interval: str,
    spot_prices: list[int],
    trades: list[ClassifiedTrade],
) -> tuple[Candle, Candle]:
    start = bucket_start(when, interval)
    spot = spot_candle(spot_prices)
    executed = execution_candle(trades)
    session.add(_row(lifecycle_id, interval, start, spot))
    session.add(_row(lifecycle_id, interval, start, executed))
    session.flush()
    return spot, executed


def apply_emissions(
    session: Session,
    *,
    block_number: int,
    lifecycle_id: int,
    copied: EmissionCopy,
) -> None:
    session.add(
        SubnetEmission(
            block_number=block_number,
            lifecycle_id=lifecycle_id,
            tao_in_emission_rao=_decimal(copied.tao_in_emission_rao),
            alpha_in_emission_rao=_decimal(copied.alpha_in_emission_rao),
            alpha_out_emission_rao=_decimal(copied.alpha_out_emission_rao),
            pending_alpha_emission_rao=_decimal(copied.pending_alpha_emission_rao),
            pending_root_emission_rao=_decimal(copied.pending_root_emission_rao),
            distribution_event_count=None,
        )
    )
    session.flush()


def _row(lifecycle_id: int, interval: str, start: datetime, candle: Candle) -> MarketCandle:
    return MarketCandle(
        candle_basis=candle.candle_basis,
        interval=interval,
        bucket_start=start,
        lifecycle_id=lifecycle_id,
        open_price_rao=_decimal(candle.open_price_rao),
        high_price_rao=_decimal(candle.high_price_rao),
        low_price_rao=_decimal(candle.low_price_rao),
        close_price_rao=_decimal(candle.close_price_rao),
        buy_tao_rao=_decimal(candle.buy_tao_rao),
        sell_tao_rao=_decimal(candle.sell_tao_rao),
        buy_alpha_rao=_decimal(candle.buy_alpha_rao),
        sell_alpha_rao=_decimal(candle.sell_alpha_rao),
        trade_count=candle.trade_count,
        vwap_numerator_rao=_decimal(candle.vwap_numerator_rao),
        vwap_denominator_rao=_decimal(candle.vwap_denominator_rao),
    )


def _decimal(value: int | None) -> Decimal | None:
    if value is None:
        return None
    return Decimal(value)
