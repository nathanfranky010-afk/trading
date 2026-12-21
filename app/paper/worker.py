"""Checkpointed paper pass. Pause and emergency stop do not send a transaction."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import and_, or_, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.errors import ConfigError
from app.database.models import Block
from app.database.models.base import whole_rao
from app.database.models.btps import PaperAccount, PaperAlert, PaperAttempt, PaperWorker
from app.database.models.btss import StrategyCheckpoint, StrategySignal
from app.config.loader import load_config
from app.paper.features import spot_returns
from app.paper.policy import PaperRiskLimits, stored_policy
from app.paper.quotes import (
    buy_waits_for_quote,
    clear_quote_hold,
    exit_needs_quote,
    held_exits_to_quote,
    note_quote_hold,
    quote_hold_decision,
    quote_hold_progress,
    signal_would_be_quoted,
    stored_quote_keys,
)
from app.paper.recheck import within_recheck_window
from app.paper.pricing import PENDING, planned_markets
from app.risk.decision import Policy, exit_alpha_rao
from app.paper.signal import propose
from app.strategy.registry import CONSUMER


@dataclass(frozen=True)
class WorkerPass:
    status: str
    processed: int
    reason: str | None
    last_block: int | None
    last_signal_id: str | None
    execution_enabled: bool


def require_test_database(url: str) -> str:
    """The paper worker opens only a database whose name ends with `_test`."""
    if not str(make_url(url).database or "").endswith("_test"):
        raise ConfigError("paper worker database name must end with _test")
    return url


def arm(
    session: Session,
    account_id: int,
    requested_rao: int,
    risk_budget: Decimal | None,
    stop_distance: Decimal | None,
    updated_at: datetime,
) -> PaperWorker:
    if requested_rao <= 0:
        raise ConfigError("amount must be positive")
    row = session.get(PaperWorker, account_id)
    if row is not None:
        if row.status == "stopped":
            raise ConfigError("stopped")
        return row
    row = PaperWorker(
        account_id=account_id,
        status="running",
        requested_rao=requested_rao,
        risk_budget=risk_budget,
        stop_distance=stop_distance,
        last_block=None,
        last_signal_id=None,
        execution_enabled=False,
        updated_at=updated_at,
    )
    session.add(row)
    session.flush()
    return row


def pause(session: Session, account_id: int, updated_at: datetime) -> str:
    row = _worker(session, account_id)
    if row.status == "stopped":
        raise ConfigError("stopped")
    row.status = "paused"
    row.updated_at = updated_at
    _alert(session, account_id, "paused", "Paper worker paused")
    session.flush()
    return row.status


def resume(session: Session, account_id: int, updated_at: datetime) -> str:
    row = _worker(session, account_id)
    if row.status == "stopped":
        raise ConfigError("stopped")
    row.status = "running"
    row.updated_at = updated_at
    session.flush()
    return row.status


def emergency_stop(session: Session, account_id: int, updated_at: datetime) -> str:
    row = _worker(session, account_id)
    row.status = "stopped"
    row.updated_at = updated_at
    _alert(session, account_id, "stopped", "Paper worker emergency stop")
    session.flush()
    return row.status


def returns_provider(session: Session, signal, cache: dict[tuple[int, int], tuple | None]):
    """Load returns only when the risk check asks. One load per subnet and block in this pass."""

    def load() -> tuple | None:
        key = (int(signal.lifecycle_id), int(signal.as_of_block))
        if key not in cache:
            cache[key] = spot_returns(session, key[0], key[1])
        return cache[key]

    return load


BAR_LAG_BLOCKS = 25


def run_once(
    session: Session,
    account_id: int,
    *,
    limit: int = 100,
    policy: Policy | None = None,
    release_backlog: bool = False,
) -> WorkerPass:
    """Process the next eligible signals. A paused or stopped worker posts nothing."""
    row = _worker(session, account_id)
    if row.status != "running":
        return WorkerPass(row.status, 0, row.status, row.last_block, row.last_signal_id, False)
    checkpoint = session.get(StrategyCheckpoint, CONSUMER)
    if checkpoint is None or checkpoint.watermark_block is None:
        return _pause(session, row, "no_strategy_checkpoint")
    settings = load_config(require_database=False)
    risk = settings.paper.risk
    if policy is None:
        policy = stored_policy(
            row,
            PaperRiskLimits(risk.max_open_positions, risk.allow_scale_in, risk.policy_version),
        )
    processed = 0
    returns_cache: dict[tuple[int, int], tuple | None] = {}
    account = session.get(PaperAccount, account_id)
    realtime = account is not None and account.mode == "REALTIME_PAPER"
    pending = list(_pending(session, row, checkpoint.watermark_block, limit))
    markets = planned_markets(session, account, pending, policy.max_spot_age_blocks) if realtime else {}
    synchronous = [pin for pin in markets.values() if pin is not None and not pin.delayed]
    stored_quotes = stored_quote_keys(session, synchronous, capital=policy.capital is not None) if realtime else set()
    from app.paper.account import snapshot
    from app.paper.churn import buy_on_cooldown, exit_waiting
    from app.paper.policy_validate import approved_exit_lifecycle_ids

    held_alpha = {int(lifecycle_id): int(amount) for lifecycle_id, amount in snapshot(session, account_id).alpha_rao.items()}
    approved_exits = approved_exit_lifecycle_ids(session, account_id) if realtime else set()
    quote_exit_ids = (
        {
            row.signal_id
            for row in held_exits_to_quote(
                session, account_id, int(checkpoint.watermark_block), settings.paper.follow.max_lag_blocks
            )
        }
        if realtime
        else set()
    )
    for signal in pending:
        # Delayed trades wait for their execution pin in propose(), never the original quote.
        pin = markets.get(signal.signal_id)
        source_clock = pin is not None and not pin.delayed
        block = session.get(Block, signal.as_of_block)
        if block is None:
            return _pause(session, row, "missing_block")
        attempt = session.scalar(
            select(PaperAttempt).where(PaperAttempt.account_id == account_id, PaperAttempt.signal_id == signal.signal_id)
        )
        price = whole_rao(signal.reference_price_rao)
        exit_alpha = exit_alpha_rao(
            signal.action,
            int(row.requested_rao),
            held_alpha.get(int(signal.lifecycle_id), 0),
            price,
        )
        exit_missing = (
            signal.signal_id in quote_exit_ids
            and int(signal.lifecycle_id) in approved_exits
            and within_recheck_window(
                int(signal.as_of_block), int(checkpoint.watermark_block), settings.paper.follow.max_lag_blocks
            )
            and exit_needs_quote(
                signal.action,
                int(signal.lifecycle_id),
                int(signal.as_of_block),
                0 if exit_alpha is None else exit_alpha,
                stored_quotes,
            )
        )
        # A sell whose own block is inside the minimum hold is not quoted and
        # does not hold the cursor. The watermark cannot make that signal eligible.
        holding = realtime and exit_waiting(session, account_id, signal, int(checkpoint.watermark_block))
        if realtime and source_clock and attempt is None and exit_missing and not holding:
            passes, waited = quote_hold_progress(account_id, signal.signal_id, int(checkpoint.watermark_block))
            decision = quote_hold_decision(quotable=True, passes_waited=passes, blocks_waited=waited)
            if decision == "wait":
                note_quote_hold(account_id, signal.signal_id, int(checkpoint.watermark_block))
                logging.getLogger("btis.workers").info(
                    "paper exit quote pending block=%s lifecycle=%s; the bar will be retried execution_enabled=false",
                    signal.as_of_block,
                    signal.lifecycle_id,
                )
                if release_backlog and _backlog(signal, int(checkpoint.watermark_block)):
                    _park(session, row, account_id, signal, "awaiting_execution_quote")
                    processed += 1
                    continue
                break
            clear_quote_hold(account_id, signal.signal_id)
            logging.getLogger("btis.workers").info(
                "paper exit quote hold released block=%s lifecycle=%s passes=%s blocks=%s execution_enabled=false",
                signal.as_of_block,
                signal.lifecycle_id,
                passes,
                waited,
            )
        cooling = realtime and signal.action == "BUY" and buy_on_cooldown(
            session, account_id, signal, int(checkpoint.watermark_block)
        )
        if realtime and source_clock and attempt is None and not cooling and buy_waits_for_quote(
            session, account_id, pin, policy, int(row.requested_rao), stored_quotes,
        ):
            passes, blocks = quote_hold_progress(account_id, signal.signal_id, int(checkpoint.watermark_block))
            decision = quote_hold_decision(
                quotable=signal_would_be_quoted(session, signal, account_id),
                passes_waited=passes,
                blocks_waited=blocks,
            )
            if decision == "wait":
                note_quote_hold(account_id, signal.signal_id, int(checkpoint.watermark_block))
                logging.getLogger("btis.workers").info(
                    "paper quote pending block=%s lifecycle=%s; the bar will be retried execution_enabled=false",
                    signal.as_of_block,
                    signal.lifecycle_id,
                )
                if release_backlog and _backlog(signal, int(checkpoint.watermark_block)):
                    _park(session, row, account_id, signal, "awaiting_execution_quote")
                    processed += 1
                    continue
                break
            clear_quote_hold(account_id, signal.signal_id)
            if decision == "release":
                logging.getLogger("btis.workers").info(
                    "paper quote hold released block=%s lifecycle=%s passes=%s blocks=%s execution_enabled=false",
                    signal.as_of_block,
                    signal.lifecycle_id,
                    passes,
                    blocks,
                )
        else:
            clear_quote_hold(account_id, signal.signal_id)
        if attempt is None:
            try:
                proposal = propose(
                    session,
                    policy,
                    account_id,
                    signal.signal_id,
                    signal.as_of,
                    int(row.requested_rao),
                    None,
                    returns_provider=returns_provider(session, signal, returns_cache),
                )
                reason = proposal.reason
                decision_id = None if proposal.decision is None else proposal.decision.decision_id
            except ConfigError as exc:
                reason = str(exc)
                decision_id = None
            if reason in PENDING:
                if release_backlog and _backlog(signal, int(checkpoint.watermark_block)):
                    _park(session, row, account_id, signal, reason)
                    processed += 1
                    continue
                break
            session.add(
                PaperAttempt(
                    account_id=account_id,
                    signal_id=signal.signal_id,
                    block_number=signal.as_of_block,
                    reason=reason,
                    decision_id=decision_id,
                )
            )
            processed += 1
        row.last_block = signal.as_of_block
        row.last_signal_id = signal.signal_id
        row.updated_at = datetime.now(timezone.utc)
        session.flush()
    if realtime:
        from app.paper.recheck import RECHECK_LIMIT, recheck_unvalidated

        recheck_unvalidated(
            session,
            account_id,
            policy,
            int(row.requested_rao),
            watermark=int(checkpoint.watermark_block),
            max_lag_blocks=settings.paper.follow.max_lag_blocks,
            limit=RECHECK_LIMIT,
            returns_for=returns_provider,
            prioritize_fresh_buys=bool(getattr(settings.paper, "wake_on_block", False)),
        )
    return WorkerPass("running", processed, None, row.last_block, row.last_signal_id, False)


def catch_up(
    session: Session,
    account_id: int,
    *,
    page: int = 100,
    max_pages: int = 40,
    policy: Policy | None = None,
    after_page=None,
) -> WorkerPass:
    """Walk every unfinished bar, parking signals that are more than one bar behind.

    A quote wait or a missing execution block on the current bar still stops the
    page. Older signals are recorded and the cursor moves, so one follow cycle
    keeps up instead of sitting at processed 0 until skip-ahead jumps.
    ``after_page`` runs after a page that moved the cursor and before the next page,
    so a signal that arrives while this pass is behind is still visible.
    """
    last = run_once(session, account_id, limit=page, policy=policy, release_backlog=True)
    total = last.processed
    for _ in range(max(0, max_pages - 1)):
        if last.status != "running" or last.processed == 0:
            break
        checkpoint = session.get(StrategyCheckpoint, CONSUMER)
        if (
            checkpoint is not None
            and checkpoint.watermark_block is not None
            and last.last_block is not None
            and int(last.last_block) >= int(checkpoint.watermark_block)
        ):
            break
        if after_page is not None:
            after_page(session, last)
        last = run_once(session, account_id, limit=page, policy=policy, release_backlog=True)
        total += last.processed
    return WorkerPass(last.status, total, last.reason, last.last_block, last.last_signal_id, False)


def _backlog(signal: StrategySignal, watermark: int) -> bool:
    return int(watermark) - int(signal.as_of_block) > BAR_LAG_BLOCKS


def _park(session: Session, row: PaperWorker, account_id: int, signal: StrategySignal, reason: str) -> None:
    existing = session.scalar(
        select(PaperAttempt).where(PaperAttempt.account_id == account_id, PaperAttempt.signal_id == signal.signal_id)
    )
    if existing is None:
        session.add(
            PaperAttempt(
                account_id=account_id,
                signal_id=signal.signal_id,
                block_number=signal.as_of_block,
                reason=reason,
            )
        )
    row.last_block = signal.as_of_block
    row.last_signal_id = signal.signal_id
    row.updated_at = datetime.now(timezone.utc)
    session.flush()


def _pause(session: Session, row: PaperWorker, reason: str) -> WorkerPass:
    row.status = "paused"
    row.updated_at = datetime.now(timezone.utc)
    _alert(session, row.account_id, reason, "Paper worker paused")
    session.flush()
    return WorkerPass("paused", 0, reason, row.last_block, row.last_signal_id, False)


def _alert(session: Session, account_id: int, code: str, message: str) -> None:
    session.add(PaperAlert(account_id=account_id, code=code, message=message))


TRADE_ACTIONS = ("BUY", "SELL", "REDUCE")


def _pending(session: Session, row: PaperWorker, watermark: int, limit: int) -> list[StrategySignal]:
    """Signals that can become a paper order. NO_SIGNAL, BLOCKED, and HOLD are not returned.

    The cursor stays on the last signal this pass handled. A page of only skipped
    actions moves the cursor to the newest signal at or before the watermark, so
    those rows are not selected again.
    """
    statement = (
        select(StrategySignal)
        .where(
            StrategySignal.as_of_block <= watermark,
            StrategySignal.action.in_(TRADE_ACTIONS),
        )
        .order_by(StrategySignal.as_of_block, StrategySignal.signal_id)
        .limit(limit)
    )
    if row.last_block is not None:
        statement = statement.where(
            or_(
                StrategySignal.as_of_block > row.last_block,
                and_(
                    StrategySignal.as_of_block == row.last_block,
                    StrategySignal.signal_id > (row.last_signal_id or ""),
                ),
            )
        )
    rows = list(session.scalars(statement).all())
    if not rows:
        _consume_skipped(session, row, watermark)
    return rows


def _consume_skipped(session: Session, row: PaperWorker, watermark: int) -> None:
    """Move the cursor to the newest stored signal when nothing tradable remains."""
    last = session.scalars(
        select(StrategySignal)
        .where(StrategySignal.as_of_block <= watermark)
        .order_by(StrategySignal.as_of_block.desc(), StrategySignal.signal_id.desc())
        .limit(1)
    ).first()
    if last is None:
        return
    cursor = (-1 if row.last_block is None else int(row.last_block), row.last_signal_id or "")
    if (int(last.as_of_block), last.signal_id) <= cursor:
        return
    row.last_block = last.as_of_block
    row.last_signal_id = last.signal_id
    row.updated_at = datetime.now(timezone.utc)
    session.flush()


def _worker(session: Session, account_id: int) -> PaperWorker:
    # An overlapping pass must see its predecessor's committed cursor and attempts.
    row = session.get(PaperWorker, account_id, with_for_update=True, populate_existing=True)
    if row is None:
        raise ConfigError("not_armed")
    return row
