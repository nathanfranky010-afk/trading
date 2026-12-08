"""Store runtime quotes for new paper signals. The chain read is the backtest worker's quote fetcher.

Nothing here approves a strategy, validates a signal, or arms an account.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.backtesting.execution.runtime_quote import DIRECTIONS, QuoteRequest
from app.database.models.base import RAO_PER_TAO
from app.database.models.btas import LiquidityEstimate
from app.database.models.btss import StrategySignal
from app.paper.universe import quote_block_window, quote_candidates
from app.workers.backtest import _store

TRADED = {**DIRECTIONS, "REDUCE": "alpha_to_tao"}


def signals_needing_quotes(
    session: Session,
    *,
    cursor_block: int | None,
    watermark: int | None,
    max_blocks: int,
    in_universe,
) -> list[StrategySignal]:
    """Traded signals on each bar from the paper cursor through the strategies watermark.

    The span is at most `max_blocks`. A subnet outside the correlation universe is not quoted.
    The quote block stays the signal block. `in_universe(lifecycle_id, block)` is that test.
    """
    if watermark is None:
        return []
    start, end = quote_block_window(cursor_block, int(watermark), max_blocks)
    rows = session.scalars(
        select(StrategySignal)
        .where(
            StrategySignal.action.in_(tuple(TRADED)),
            StrategySignal.as_of_block > start,
            StrategySignal.as_of_block <= end,
        )
        .order_by(StrategySignal.as_of_block, StrategySignal.lifecycle_id, StrategySignal.signal_id)
    ).all()
    return quote_candidates(rows, start=start, end=end, in_universe=in_universe)


def quote_plan(signals, sizes_tao, stored: set[tuple[int, int, str, int]]) -> list[QuoteRequest]:
    """One request per missing size at the signal block. HOLD and blocked rows add none."""
    planned: list[QuoteRequest] = []
    seen: set[tuple[int, int, str, int]] = set()
    for signal in signals:
        direction = TRADED.get(signal.action)
        if direction is None:
            continue
        for size in sizes_tao:
            size_rao = int(size) * RAO_PER_TAO
            if size_rao <= 0:
                continue
            key = (int(signal.lifecycle_id), int(signal.as_of_block), direction, size_rao)
            if key in stored or key in seen:
                continue
            seen.add(key)
            planned.append(
                QuoteRequest(
                    lifecycle_id=int(signal.lifecycle_id),
                    netuid=int(signal.netuid),
                    block_number=int(signal.as_of_block),
                    direction=direction,
                    size_rao=size_rao,
                )
            )
    return planned


def stored_quote_keys(session: Session, signals) -> set[tuple[int, int, str, int]]:
    lifecycles = {int(signal.lifecycle_id) for signal in signals}
    blocks = {int(signal.as_of_block) for signal in signals}
    if not lifecycles or not blocks:
        return set()
    rows = session.scalars(
        select(LiquidityEstimate).where(
            LiquidityEstimate.lifecycle_id.in_(lifecycles),
            LiquidityEstimate.block_number.in_(blocks),
            LiquidityEstimate.stale.is_(False),
        )
    ).all()
    return {(int(row.lifecycle_id), int(row.block_number), row.direction, int(row.size_rao)) for row in rows}


def record_quotes(session: Session, signals, sizes_tao, fetch, *, stored: set[tuple[int, int, str, int]] | None = None, now: datetime) -> int:
    """Fetch missing quotes and store them. A signal row is not modified."""
    known = stored if stored is not None else stored_quote_keys(session, signals)
    plan = quote_plan(signals, sizes_tao, known)
    if not plan:
        return 0
    results = fetch(plan)
    _store(session, results, now)
    return sum(1 for quote in results.values() if quote is not None)
