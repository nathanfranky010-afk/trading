"""Point-in-time replay. The same strategy function runs on the rows available at the clock."""

from __future__ import annotations

from dataclasses import replace

from app.strategy.contracts import Signal, StrategyContext, signal_from


def point_in_time(context: StrategyContext) -> StrategyContext:
    """Drop rows whose block is after `as_of_block`. A candle without a block stays visible."""
    block = context.as_of_block
    return replace(
        context,
        features=tuple(row for row in context.features if row.as_of_block <= block),
        quotes=tuple(row for row in context.quotes if row.block_number <= block),
        regime_history=tuple(row for row in context.regime_history if row.block_number <= block),
        candles=tuple(row for row in context.candles if row.block_number is None or row.block_number <= block),
    )


def replay(strategy: object, context: StrategyContext) -> Signal:
    visible = point_in_time(context)
    decision = strategy.evaluate(visible)  # type: ignore[attr-defined]
    return signal_from(strategy.name, strategy.version, visible, decision)  # type: ignore[attr-defined]
