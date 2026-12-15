"""Store runtime quotes for new paper signals. The chain read is read-only.

Nothing here approves a strategy, validates a signal, or arms an account.
The database session that built the plan is closed before the chain calls run.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.backtesting.execution.runtime_quote import DIRECTIONS, QuoteRequest
from app.collectors.blocks.catchup import provider_limited
from app.core.errors import ConfigError, ParseError, RuntimeUnsupported
from app.analytics.liquidity import MODEL_VERSION, usable_output
from app.database.models.base import RAO_PER_TAO, whole_rao
from app.database.models.btas import LiquidityEstimate
from app.database.models.btss import StrategySignal
from app.paper.universe import quote_candidates, quote_query_start
from app.paper.pricing import ExecutionPin
from app.workers.backtest import _store

TRADED = {**DIRECTIONS, "REDUCE": "alpha_to_tao"}
BUY_DIRECTION = "tao_to_alpha"
SELL_DIRECTION = "alpha_to_tao"
EXIT_QUOTE_ACTIONS = ("SELL", "REDUCE")
log = logging.getLogger("btis.workers")


def signals_needing_quotes(
    session: Session,
    *,
    cursor_block: int | None,
    watermark: int | None,
    max_blocks: int,
    in_universe,
    actions: tuple[str, ...] | None = None,
) -> list[StrategySignal]:
    """Traded signals on each bar from the paper cursor through the strategies watermark.

    The span is at most `max_blocks`. A subnet outside the correlation universe is not quoted.
    The quote block stays the signal block. `in_universe(lifecycle_id, block)` is that test.
    """
    if watermark is None:
        return []
    end = int(watermark)
    start = quote_query_start(cursor_block, end, max_blocks)
    chosen = tuple(TRADED) if actions is None else actions
    rows = session.scalars(
        select(StrategySignal)
        .where(
            StrategySignal.action.in_(chosen),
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


def stored_quote_keys(session: Session, signals, *, capital: bool = False) -> set[tuple[int, int, str, int]]:
    signals = list(signals)
    lifecycles = {int(signal.lifecycle_id) for signal in signals}
    blocks = {int(signal.as_of_block) for signal in signals}
    if not lifecycles or not blocks:
        return set()
    statement = select(LiquidityEstimate).where(
        LiquidityEstimate.lifecycle_id.in_(lifecycles),
        LiquidityEstimate.block_number.in_(blocks),
        LiquidityEstimate.stale.is_(False),
    )
    if capital:
        statement = statement.where(LiquidityEstimate.model_version == MODEL_VERSION)
    rows = session.scalars(statement).all()
    pins = {(s.lifecycle_id, s.as_of_block): s for s in signals if isinstance(s, ExecutionPin)}
    stored = set()
    for row in rows:
        pin = pins.get((row.lifecycle_id, row.block_number))
        output = usable_output(row, require_fee=capital or pin is not None)
        if output is None or (pin is not None and (not pin.accepts(row) or output == 0)):
            continue
        stored.add((row.lifecycle_id, row.block_number, row.direction, int(row.size_rao)))
    return stored


def held_exits_to_quote(session: Session, account_id: int, watermark: int | None, max_lag_blocks: int) -> list[StrategySignal]:
    """The newest SELL or REDUCE on each held lifecycle whose opener is still approved.

    Older exits on the same lifecycle are not quoted. A validated exit whose
    opening buy is no longer approved is not quoted. The window is the lag cap.
    The alpha rao to quote is chosen later, in ``needed_exit_quotes``, at the
    signal block. An exit still inside the minimum hold is not quoted. An
    exit whose attempt is ``min_hold`` and whose hold has elapsed is quoted
    even below the lag floor, until ``max_lag`` blocks after
    ``max(signal block, opened + minimum hold)``.
    """
    if watermark is None or max_lag_blocks < 0:
        return []
    from app.paper.policy_validate import (
        EXIT_ACTIONS,
        approved_exit_lifecycle_ids,
        held_lifecycle_ids,
        without_foreign_stops,
    )

    held = held_lifecycle_ids(session, account_id)
    if not held:
        return []
    floor = int(watermark) - int(max_lag_blocks)
    window = (
        StrategySignal.action.in_(EXIT_ACTIONS),
        StrategySignal.lifecycle_id.in_(held),
        StrategySignal.validation_status.in_(("UNVALIDATED", "VALIDATION_PENDING", "VALIDATED")),
        StrategySignal.execution_enabled.is_(False),
        StrategySignal.as_of_block <= int(watermark),
    )
    rows = list(
        session.scalars(
            select(StrategySignal)
            .where(*window, StrategySignal.as_of_block >= floor)
            .order_by(StrategySignal.as_of_block, StrategySignal.signal_id)
        ).all()
    )
    rows.extend(_deferred_exits_past_the_lag_floor(session, account_id, int(watermark), int(max_lag_blocks), held, floor))
    rows = without_foreign_stops(session, account_id, rows)
    approved = approved_exit_lifecycle_ids(session, account_id)
    newest: dict[int, StrategySignal] = {}
    for row in rows:
        if int(row.lifecycle_id) not in approved:
            continue
        current = newest.get(int(row.lifecycle_id))
        if current is None or (int(row.as_of_block), row.signal_id) >= (int(current.as_of_block), current.signal_id):
            newest[int(row.lifecycle_id)] = row
    from app.paper.churn import exit_waiting

    chosen = sorted(newest.values(), key=lambda row: (int(row.as_of_block), row.signal_id))
    return [row for row in chosen if not exit_waiting(session, account_id, row, int(watermark))]


def _deferred_exits_past_the_lag_floor(session, account_id: int, watermark: int, max_lag_blocks: int, held: set[int], floor: int):
    """min_hold exits the lag floor dropped, still inside the anchored quote window.

    The quote block stays the signal block. The fill reads that block, and the
    chain read is the same historical swap the other exit quotes already use.
    """
    from app.database.models.btps import PaperAttempt
    from app.paper.churn import deferred_exit_quotable, exit_waiting, position_opened_block
    from app.paper.policy_validate import EXIT_ACTIONS

    if not held:
        return []
    rows = session.scalars(
        select(StrategySignal)
        .join(PaperAttempt, PaperAttempt.signal_id == StrategySignal.signal_id)
        .where(
            PaperAttempt.account_id == account_id,
            PaperAttempt.reason == "min_hold",
            StrategySignal.action.in_(EXIT_ACTIONS),
            StrategySignal.lifecycle_id.in_(held),
            StrategySignal.validation_status.in_(("UNVALIDATED", "VALIDATION_PENDING", "VALIDATED")),
            StrategySignal.execution_enabled.is_(False),
            StrategySignal.as_of_block < floor,
            StrategySignal.as_of_block <= watermark,
        )
        .order_by(StrategySignal.as_of_block, StrategySignal.signal_id)
    ).all()
    kept = []
    for row in rows:
        if exit_waiting(session, account_id, row, watermark):
            continue
        opened = position_opened_block(session, account_id, int(row.lifecycle_id))
        if deferred_exit_quotable(int(row.as_of_block), opened, watermark, max_lag_blocks):
            kept.append(row)
    return kept


def needed_exit_quotes(
    signals,
    requested_tao_rao: int,
    held_alpha: dict[int, int],
    stored: set[tuple[int, int, str, int]],
) -> list[QuoteRequest]:
    """One alpha_to_tao quote per held exit, at the alpha rao the fill will send.

    ``requested_tao_rao`` is the paper order size in TAO rao. ``size_rao`` on
    the request is alpha rao. A SELL is quoted at the full held alpha. A
    REDUCE is quoted at the alpha worth of that TAO at the signal's reference
    price, capped at the held alpha. The fill reads ``liquidity_estimates``
    for this lifecycle, the signal block, direction ``alpha_to_tao``, and
    that same ``size_rao``.
    """
    from app.risk.decision import exit_alpha_rao

    if requested_tao_rao <= 0:
        return []
    planned: list[QuoteRequest] = []
    seen: set[tuple[int, int, str, int]] = set()
    for signal in signals:
        price = getattr(signal, "reference_price_rao", None)
        size = exit_alpha_rao(
            signal.action,
            int(requested_tao_rao),
            int(held_alpha.get(int(signal.lifecycle_id), 0)),
            whole_rao(price),
        )
        if size is None or signal.action not in EXIT_QUOTE_ACTIONS:
            continue
        key = (int(signal.lifecycle_id), int(signal.as_of_block), SELL_DIRECTION, int(size))
        if key in stored or key in seen:
            continue
        seen.add(key)
        planned.append(
            QuoteRequest(
                lifecycle_id=int(signal.lifecycle_id),
                netuid=int(signal.netuid),
                block_number=int(signal.as_of_block),
                direction=SELL_DIRECTION,
                size_rao=int(size),
            )
        )
    return planned


def needed_buy_quotes(signals, size_rao: int, stored: set[tuple[int, int, str, int]]) -> list[QuoteRequest]:
    """One buy quote per pending BUY, at the paper order size. Other sizes are not requested."""
    if size_rao <= 0:
        return []
    planned: list[QuoteRequest] = []
    seen: set[tuple[int, int, str, int]] = set()
    for signal in signals:
        if signal.action != "BUY":
            continue
        key = (int(signal.lifecycle_id), int(signal.as_of_block), BUY_DIRECTION, int(size_rao))
        if key in stored or key in seen:
            continue
        seen.add(key)
        planned.append(
            QuoteRequest(
                lifecycle_id=int(signal.lifecycle_id),
                netuid=int(signal.netuid),
                block_number=int(signal.as_of_block),
                direction=BUY_DIRECTION,
                size_rao=int(size_rao),
            )
        )
    return planned


def buy_needs_quote(action: str, lifecycle_id: int, block: int, size_rao: int, stored: set[tuple[int, int, str, int]]) -> bool:
    """A BUY with no stored quote at its order size waits. The pass does not record a rejection."""
    if action != "BUY" or size_rao <= 0:
        return False
    return (int(lifecycle_id), int(block), BUY_DIRECTION, int(size_rao)) not in stored


def buy_waits_for_quote(session, account_id, signal, policy, fixed_rao, stored) -> bool:
    if signal.action == "BUY" and policy.capital is not None:
        from app.paper.capital import assess_purchase

        _, needed = assess_purchase(session, account_id, signal, policy)
        return bool(needed)
    return buy_needs_quote(signal.action, signal.lifecycle_id, signal.as_of_block, fixed_rao, stored)


def exit_needs_quote(action: str, lifecycle_id: int, block: int, alpha_rao: int, stored: set[tuple[int, int, str, int]]) -> bool:
    """A held exit with no alpha_to_tao quote at this alpha rao waits. No final no_quote is written."""
    if action not in EXIT_QUOTE_ACTIONS or alpha_rao <= 0:
        return False
    return (int(lifecycle_id), int(block), SELL_DIRECTION, int(alpha_rao)) not in stored


QUOTE_HOLD_PASSES = 4
QUOTE_HOLD_BLOCKS = 30
_holds: dict[tuple[int, str], tuple[int, int]] = {}


def reset_quote_holds() -> None:
    _holds.clear()


def quote_hold_progress(account_id: int, signal_id: str, watermark: int) -> tuple[int, int]:
    """Passes already waited, and how far the watermark has moved since the first wait."""
    passes, started = _holds.get((int(account_id), signal_id), (0, int(watermark)))
    return passes, int(watermark) - int(started)


def note_quote_hold(account_id: int, signal_id: str, watermark: int) -> None:
    key = (int(account_id), signal_id)
    passes, started = _holds.get(key, (0, int(watermark)))
    _holds[key] = (passes + 1, started)


def clear_quote_hold(account_id: int, signal_id: str) -> None:
    _holds.pop((int(account_id), signal_id), None)


def quote_hold_decision(*, quotable: bool, passes_waited: int, blocks_waited: int) -> str:
    """`wait`, `release`, or `proceed`.

    A buy paper will not quote proceeds to its normal rejection. A quotable buy
    waits until the pass cap or the watermark moves the block cap, then the
    caller records `no_quote` and advances.
    """
    if not quotable:
        return "proceed"
    if passes_waited >= QUOTE_HOLD_PASSES or blocks_waited >= QUOTE_HOLD_BLOCKS:
        return "release"
    return "wait"


def signal_would_be_quoted(session, signal, account_id: int | None = None) -> bool:
    """Paper requests a chain quote only for a validated, approved BUY inside the universe.

    A buy on re-entry cooldown is not quoted. The pass records ``reentry_cooldown``
    instead of waiting for a quote.
    """
    if getattr(signal, "action", None) != "BUY":
        return False
    if getattr(signal, "validation_status", None) != "VALIDATED":
        return False
    from app.paper.universe import signal_outside_universe
    from app.strategy.validation import strategy_allows

    version_id = getattr(signal, "version_id", None)
    if version_id is None or strategy_allows(session, int(version_id)) is not None:
        return False
    if account_id is not None and _buy_cooled(session, int(account_id), signal):
        return False
    return not signal_outside_universe(session, int(signal.lifecycle_id), int(signal.as_of_block))


def _buy_cooled(session, account_id: int, signal) -> bool:
    from app.database.models.btss import StrategyCheckpoint
    from app.paper.churn import buy_on_cooldown
    from app.strategy.registry import CONSUMER

    checkpoint = session.get(StrategyCheckpoint, CONSUMER)
    now = None if checkpoint is None or checkpoint.watermark_block is None else int(checkpoint.watermark_block)
    return buy_on_cooldown(session, account_id, signal, now)


def fetch_then_store(plan, fetch, store) -> tuple[int, int]:
    """Fetch only after the plan session is closed. Returns stored quotes and failed requests."""
    if not plan:
        return (0, 0)
    results = fetch(plan)
    stored = int(store(results))
    failed = sum(1 for quote in results.values() if quote is None)
    return stored, failed


def _retryable(exc: BaseException) -> bool:
    if isinstance(exc, (RuntimeUnsupported, ParseError, ValueError, ConfigError)):
        return False
    return True


async def gather_quotes(requests, quote_one, *, concurrency: int, attempts: int, backoff: float, backoff_cap: float, sleep) -> dict:
    """Read quotes together. A rate-limit or connection error waits and tries again."""
    gate = asyncio.Semaphore(max(1, concurrency))
    results: dict = {}

    async def run(request) -> None:
        delay = backoff
        for attempt in range(1, attempts + 1):
            async with gate:
                try:
                    results[request] = await quote_one(request)
                    return
                except RuntimeUnsupported:
                    results[request] = None
                    return
                except Exception as exc:
                    if attempt == attempts or not _retryable(exc):
                        results[request] = None
                        return
                    limited = provider_limited(exc)
                    log.warning(
                        "quote retry %s/%s block=%s netuid=%s %s",
                        attempt,
                        attempts,
                        request.block_number,
                        request.netuid,
                        "rate_limit" if limited else type(exc).__name__,
                    )
            await sleep(delay)
            delay = min(backoff_cap, delay * 2)

    await asyncio.gather(*(run(request) for request in requests))
    return results


def paper_chain_fetcher(settings):
    """Read-only runtime quotes for paper. Concurrency and retries come from paper.quotes."""

    cfg = settings.paper.quotes

    def fetch(requests: list[QuoteRequest]) -> dict:
        if not requests:
            return {}
        return asyncio.run(_paper_fetch(settings, requests, cfg))

    return fetch


async def _paper_fetch(settings, requests: list[QuoteRequest], cfg) -> dict:
    from app.analytics.liquidity import RuntimeQuote
    from app.blockchain.market import MarketStateReader
    from app.blockchain.sdk import SdkChainReader

    reader = SdkChainReader(settings.chain)
    await reader.connect()
    market = MarketStateReader(reader)

    async def one(request: QuoteRequest):
        if request.direction == BUY_DIRECTION:
            quote = await market.quote_tao_for_alpha(request.netuid, request.size_rao, request.block_number)
            return RuntimeQuote(quote.alpha_rao, quote.tao_fee_rao, quote.tao_slippage_rao)
        # alpha_to_tao: size_rao is alpha rao in. The stored output is TAO rao out.
        quote = await market.quote_alpha_for_tao(request.netuid, request.size_rao, request.block_number)
        return RuntimeQuote(quote.tao_rao, quote.alpha_fee_rao, quote.tao_slippage_rao)

    try:
        return await gather_quotes(
            requests,
            one,
            concurrency=cfg.concurrency,
            attempts=cfg.attempts,
            backoff=cfg.backoff_seconds,
            backoff_cap=cfg.backoff_cap_seconds,
            sleep=asyncio.sleep,
        )
    finally:
        await reader.close()


def record_quotes(session: Session, signals, sizes_tao, fetch, *, stored: set[tuple[int, int, str, int]] | None = None, now: datetime) -> int:
    """Fetch missing quotes and store them. A signal row is not modified."""
    known = stored if stored is not None else stored_quote_keys(session, signals)
    plan = quote_plan(signals, sizes_tao, known)
    if not plan:
        return 0
    results = fetch(plan)
    _store(session, results, now)
    return sum(1 for quote in results.values() if quote is not None)
