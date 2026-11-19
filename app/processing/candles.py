"""Spot and execution candles. An empty execution bucket stays NULL."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from app.processing.trades import ClassifiedTrade

_SECONDS = {
    "1m": 60,
    "5m": 300,
    "15m": 900,
    "1h": 3600,
    "4h": 14400,
    "24h": 86400,
    "7d": 7 * 86400,
    "30d": 30 * 86400,
}


@dataclass(frozen=True)
class Candle:
    candle_basis: str
    open_price_rao: int | None
    high_price_rao: int | None
    low_price_rao: int | None
    close_price_rao: int | None
    buy_tao_rao: int | None
    sell_tao_rao: int | None
    buy_alpha_rao: int | None
    sell_alpha_rao: int | None
    trade_count: int | None
    vwap_numerator_rao: int | None
    vwap_denominator_rao: int | None


def bucket_start(when: datetime, interval: str) -> datetime:
    if interval not in _SECONDS:
        raise ValueError(f"unknown interval {interval}")
    when = when.astimezone(timezone.utc)
    epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
    seconds = int((when - epoch).total_seconds())
    width = _SECONDS[interval]
    return datetime.fromtimestamp(seconds - seconds % width, tz=timezone.utc)


def spot_candle(prices: list[int]) -> Candle:
    if not prices:
        return _empty("spot_state")
    return Candle(
        candle_basis="spot_state",
        open_price_rao=prices[0],
        high_price_rao=max(prices),
        low_price_rao=min(prices),
        close_price_rao=prices[-1],
        buy_tao_rao=None,
        sell_tao_rao=None,
        buy_alpha_rao=None,
        sell_alpha_rao=None,
        trade_count=None,
        vwap_numerator_rao=None,
        vwap_denominator_rao=None,
    )


def execution_candle(trades: list[ClassifiedTrade]) -> Candle:
    priced = [trade for trade in trades if trade.execution_price_rao is not None]
    if not priced:
        return _empty("executed_trade")
    buys = [trade for trade in priced if trade.tx_type == "alpha_buy"]
    sells = [trade for trade in priced if trade.tx_type == "alpha_sell"]
    prices = [trade.execution_price_rao for trade in priced]
    return Candle(
        candle_basis="executed_trade",
        open_price_rao=prices[0],
        high_price_rao=max(prices),
        low_price_rao=min(prices),
        close_price_rao=prices[-1],
        buy_tao_rao=sum(trade.execution_tao_rao or 0 for trade in buys),
        sell_tao_rao=sum(trade.execution_tao_rao or 0 for trade in sells),
        buy_alpha_rao=sum(trade.execution_alpha_rao or 0 for trade in buys),
        sell_alpha_rao=sum(trade.execution_alpha_rao or 0 for trade in sells),
        trade_count=len(priced),
        vwap_numerator_rao=sum(trade.execution_tao_rao or 0 for trade in priced),
        vwap_denominator_rao=sum(trade.execution_alpha_rao or 0 for trade in priced),
    )


def _empty(basis: str) -> Candle:
    return Candle(
        candle_basis=basis,
        open_price_rao=None,
        high_price_rao=None,
        low_price_rao=None,
        close_price_rao=None,
        buy_tao_rao=None,
        sell_tao_rao=None,
        buy_alpha_rao=None,
        sell_alpha_rao=None,
        trade_count=None,
        vwap_numerator_rao=None,
        vwap_denominator_rao=None,
    )
