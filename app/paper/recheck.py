"""Retry a paper attempt that was recorded before the signal was validated.

Skip-ahead can pass a BUY that is still unvalidated. Once that signal is
validated and its strategy version is approved, one later pass runs it through
the same gates. An UNVALIDATED SELL or REDUCE for a lifecycle this account
holds is validated first, when the strategy that opened the position is still
APPROVED, and then retried the same way. Other rejection reasons stay as they
are. The cursor does not move. execution_enabled stays false.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.database.models.base import whole_rao
from app.database.models.btps import PaperAccount, PaperAlert, PaperAttempt
from app.database.models.btss import StrategySignal
from app.paper.churn import exit_waiting
from app.paper.policy_validate import (
    EXIT_ACTIONS,
    _supersede,
    approved_exit_lifecycle_ids,
    validate_held_exits,
    without_foreign_stops,
)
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
from app.paper.signal import propose
from app.paper.pricing import PENDING, planned_markets
from app.strategy.validation import approved_version_ids

RECHECK_LIMIT = 10
log = logging.getLogger("btis.workers")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _exit_quote_on_hold(
    session: Session,
    account_id: int,
    signal: StrategySignal,
    requested_tao_rao: int,
    watermark: int | None,
    max_lag_blocks: int,
    stored: set[tuple[int, int, str, int]],
) -> bool:
    """True only while the quote plan's exit is inside an open quote hold.

    ``requested_tao_rao`` is the paper order size in TAO rao. The alpha rao
    the hold looks up is the same size the quote plan requests. A late exit
    with no hold yet is rechecked, as it was before the hold existed. The
    hold uses the same account and signal key as the worker. Once the pass
    or block cap is reached, recheck resolves the attempt.
    """
    if signal.action not in EXIT_ACTIONS or watermark is None:
        return False
    if not within_recheck_window(int(signal.as_of_block), int(watermark), max_lag_blocks):
        return False
    planned = held_exits_to_quote(session, account_id, int(watermark), max_lag_blocks)
    if signal.signal_id not in {row.signal_id for row in planned}:
        return False
    from app.paper.account import snapshot
    from app.risk.decision import exit_alpha_rao

    held = int(snapshot(session, account_id).alpha_rao.get(int(signal.lifecycle_id), 0))
    price = whole_rao(signal.reference_price_rao)
    size = exit_alpha_rao(signal.action, requested_tao_rao, held, price)
    if size is None or not exit_needs_quote(
        signal.action, int(signal.lifecycle_id), int(signal.as_of_block), size, stored
    ):
        return False
    passes, waited = quote_hold_progress(account_id, signal.signal_id, int(watermark))
    if passes == 0 and waited == 0:
        return False
    return quote_hold_decision(quotable=True, passes_waited=passes, blocks_waited=waited) == "wait"


def within_recheck_window(block: int, watermark: int, max_lag_blocks: int) -> bool:
    """True when the signal block is not past the watermark and not older than the lag cap."""
    lag = int(watermark) - int(block)
    return 0 <= lag <= int(max_lag_blocks)


def _retry_filters(account_id: int, floor: int, watermark: int, exit_gate):
    return (
        PaperAttempt.account_id == account_id,
        PaperAttempt.reason.in_(("unvalidated", *tuple(PENDING), "awaiting_execution_quote")),
        StrategySignal.validation_status == "VALIDATED",
        StrategySignal.execution_enabled.is_(False),
        or_(
            and_(StrategySignal.action == "BUY", StrategySignal.version_id.in_(approved_version_ids())),
            exit_gate,
        ),
        StrategySignal.as_of_block >= floor,
        StrategySignal.as_of_block <= int(watermark),
    )


def unvalidated_retries(
    session: Session,
    account_id: int,
    watermark: int | None,
    max_lag_blocks: int,
    limit: int,
    *,
    prioritize_fresh_buys: bool = False,
):
    """Unvalidated attempts whose signal is now validated and approved, inside the lag window.

    Default order is oldest block, then signal id. When ``prioritize_fresh_buys``
    is true, BUY attempts still marked ``unvalidated`` are taken first, newest
    block then signal id, and the remaining slots stay oldest-first. The total
    stays bounded by ``limit``.
    """
    if watermark is None or limit <= 0 or max_lag_blocks < 0:
        return []
    floor = int(watermark) - int(max_lag_blocks)
    approved_exits = approved_exit_lifecycle_ids(session, account_id)
    exit_gate = (
        and_(StrategySignal.action.in_(EXIT_ACTIONS), StrategySignal.lifecycle_id.in_(approved_exits))
        if approved_exits
        else and_(StrategySignal.action.in_(EXIT_ACTIONS), StrategySignal.signal_id.is_(None))
    )
    filters = _retry_filters(account_id, floor, int(watermark), exit_gate)
    if not prioritize_fresh_buys:
        return list(
            session.scalars(
                select(StrategySignal)
                .join(PaperAttempt, PaperAttempt.signal_id == StrategySignal.signal_id)
                .where(*filters)
                .order_by(StrategySignal.as_of_block, StrategySignal.signal_id)
                .limit(int(limit))
            ).all()
        )
    fresh = list(
        session.scalars(
            select(StrategySignal)
            .join(PaperAttempt, PaperAttempt.signal_id == StrategySignal.signal_id)
            .where(
                *filters,
                PaperAttempt.reason == "unvalidated",
                StrategySignal.action == "BUY",
            )
            .order_by(StrategySignal.as_of_block.desc(), StrategySignal.signal_id.desc())
            .limit(int(limit))
        ).all()
    )
    remaining = int(limit) - len(fresh)
    if remaining <= 0:
        return fresh
    taken = {signal.signal_id for signal in fresh}
    older = list(
        session.scalars(
            select(StrategySignal)
            .join(PaperAttempt, PaperAttempt.signal_id == StrategySignal.signal_id)
            .where(*filters)
            .order_by(StrategySignal.as_of_block, StrategySignal.signal_id)
            .limit(int(limit) + len(taken))
        ).all()
    )
    filled = list(fresh)
    for signal in older:
        if signal.signal_id in taken:
            continue
        filled.append(signal)
        if len(filled) >= int(limit):
            break
    return filled


def recheck_unvalidated(
    session: Session,
    account_id: int,
    policy,
    requested_rao: int,
    *,
    watermark: int | None,
    max_lag_blocks: int,
    limit: int = RECHECK_LIMIT,
    returns_for,
    prioritize_fresh_buys: bool = False,
) -> int:
    """Fill or reject the bounded retry set. A quotable buy with no quote stays unvalidated.

    Held exits that are still UNVALIDATED are validated before the retry query.
    The previous reason is kept on a `recheck` alert. The attempt row becomes the new outcome.
    A second call does not select that signal, and a stored fill is not posted again.
    """
    if limit > 0 and watermark is not None:
        validate_held_exits(
            session,
            account_id,
            _now(),
            watermark=int(watermark),
            max_lag_blocks=max_lag_blocks,
            limit=limit,
        )
    signals = unvalidated_retries(
        session,
        account_id,
        watermark,
        max_lag_blocks,
        limit,
        prioritize_fresh_buys=prioritize_fresh_buys,
    )
    markets = planned_markets(session, session.get(PaperAccount, account_id), signals, policy.max_spot_age_blocks) if signals else {}
    stored = stored_quote_keys(session, [p for p in markets.values() if p is not None and not p.delayed], capital=policy.capital is not None)
    cache: dict[tuple[int, int], tuple | None] = {}
    updated = 0
    for signal in signals:
        pin = markets.get(signal.signal_id)
        source_clock = pin is not None and not pin.delayed
        if (
            source_clock and signal.action == "BUY"
            and signal_would_be_quoted(session, signal, account_id)
            and buy_waits_for_quote(session, account_id, pin, policy, int(requested_rao), stored)
        ):
            continue
        if source_clock and _exit_quote_on_hold(
            session,
            account_id,
            signal,
            int(requested_rao),
            watermark,
            max_lag_blocks,
            stored,
        ):
            continue
        proposal = propose(
            session,
            policy,
            account_id,
            signal.signal_id,
            signal.as_of,
            int(requested_rao),
            None,
            returns_provider=returns_for(session, signal, cache),
            ignore_cursor_stale=True,
        )
        if proposal.reason == "unvalidated" or proposal.reason in PENDING:
            continue
        attempt = session.scalar(
            select(PaperAttempt).where(
                PaperAttempt.account_id == account_id,
                PaperAttempt.signal_id == signal.signal_id,
            )
        )
        if attempt is None or attempt.reason not in {"unvalidated", *PENDING, "awaiting_execution_quote"}:
            continue
        prior = attempt.reason
        attempt.reason = proposal.reason
        attempt.decision_id = None if proposal.decision is None else proposal.decision.decision_id
        session.add(
            PaperAlert(
                account_id=account_id,
                code="recheck",
                message=(
                    f"signal_id={signal.signal_id} block={int(signal.as_of_block)} "
                    f"prior_reason={prior} reason={proposal.reason}"
                ),
            )
        )
        updated += 1
    updated += _recheck_min_hold(
        session,
        account_id,
        policy,
        int(requested_rao),
        watermark,
        limit,
        returns_for,
    )
    if updated:
        session.flush()
        log.info("paper recheck updated=%s execution_enabled=false", updated)
    return updated


def _recheck_min_hold(session, account_id, policy, requested_rao, watermark, limit, returns_for) -> int:
    """Fill a deferred exit once the minimum hold has elapsed.

    The attempt stays ``min_hold`` while the position is young, and while the
    quote hold is still waiting after the hold elapses. The cursor does not move.
    A missing quote is not a final ``no_quote`` until the same pass and block cap
    a buy uses.
    """
    if watermark is None or limit <= 0:
        return 0
    signals = _deferred_exits(session, account_id, int(watermark), limit)
    if not signals:
        return 0
    markets = planned_markets(session, session.get(PaperAccount, account_id), signals, policy.max_spot_age_blocks)
    stored = stored_quote_keys(session, [p for p in markets.values() if p is not None and not p.delayed], capital=policy.capital is not None)
    cache: dict[tuple[int, int], tuple | None] = {}
    updated = 0
    for signal in signals:
        if exit_waiting(session, account_id, signal, int(watermark)):
            continue
        from app.paper.account import snapshot
        from app.risk.decision import exit_alpha_rao

        held = int(snapshot(session, account_id).alpha_rao.get(int(signal.lifecycle_id), 0))
        price = whole_rao(signal.reference_price_rao)
        size = exit_alpha_rao(signal.action, int(requested_rao), held, price)
        pin = markets.get(signal.signal_id)
        if pin is not None and not pin.delayed and size is not None and exit_needs_quote(
            signal.action, int(signal.lifecycle_id), int(signal.as_of_block), size, stored
        ):
            passes, waited = quote_hold_progress(account_id, signal.signal_id, int(watermark))
            if quote_hold_decision(quotable=True, passes_waited=passes, blocks_waited=waited) == "wait":
                note_quote_hold(account_id, signal.signal_id, int(watermark))
                continue
            clear_quote_hold(account_id, signal.signal_id)
        proposal = propose(
            session,
            policy,
            account_id,
            signal.signal_id,
            signal.as_of,
            int(requested_rao),
            None,
            returns_provider=returns_for(session, signal, cache),
            ignore_cursor_stale=True,
        )
        if proposal.reason == "min_hold" or proposal.reason in PENDING:
            continue
        attempt = session.scalar(
            select(PaperAttempt).where(
                PaperAttempt.account_id == account_id,
                PaperAttempt.signal_id == signal.signal_id,
            )
        )
        if attempt is None or attempt.reason != "min_hold":
            continue
        prior = attempt.reason
        attempt.reason = proposal.reason
        attempt.decision_id = None if proposal.decision is None else proposal.decision.decision_id
        session.add(
            PaperAlert(
                account_id=account_id,
                code="recheck",
                message=(
                    f"signal_id={signal.signal_id} block={int(signal.as_of_block)} "
                    f"prior_reason={prior} reason={proposal.reason}"
                ),
            )
        )
        updated += 1
    return updated


def _deferred_exits(session: Session, account_id: int, watermark: int, limit: int):
    """min_hold attempts that are still the newest approved exit on their lifecycle.

    The lag floor does not apply. Supersede only scans that floor, so an older
    deferred exit below it is expired here when a newer exit exists. Ordering
    matches ``held_exits_to_quote``: later block, then signal id.
    """
    approved = approved_exit_lifecycle_ids(session, account_id)
    if not approved or limit <= 0:
        return []
    candidates = list(
        session.scalars(
            select(StrategySignal)
            .join(PaperAttempt, PaperAttempt.signal_id == StrategySignal.signal_id)
            .where(
                PaperAttempt.account_id == account_id,
                PaperAttempt.reason == "min_hold",
                StrategySignal.action.in_(EXIT_ACTIONS),
                StrategySignal.lifecycle_id.in_(approved),
                StrategySignal.validation_status == "VALIDATED",
                StrategySignal.execution_enabled.is_(False),
                StrategySignal.as_of_block <= int(watermark),
            )
            .order_by(StrategySignal.as_of_block, StrategySignal.signal_id)
        ).all()
    )
    if not candidates:
        return []
    newest = _newest_approved_exit(session, account_id, approved, int(watermark))
    kept = []
    now = _now()
    for signal in candidates:
        chosen = newest.get(int(signal.lifecycle_id))
        if chosen is not None and chosen.signal_id == signal.signal_id:
            kept.append(signal)
            continue
        if chosen is not None:
            _supersede(session, account_id, signal, chosen.signal_id, now)
    return kept[: int(limit)]


def _newest_approved_exit(
    session: Session, account_id: int, lifecycles: set[int], watermark: int
) -> dict[int, StrategySignal]:
    """Newest SELL or REDUCE per lifecycle at or before the watermark.

    A reversion stop from a version that did not open the position is removed
    first, matching ``held_exits_to_quote``. The lag floor is not applied, so
    a deferred exit below that floor is compared with a newer one inside it.
    """
    rows = list(
        session.scalars(
            select(StrategySignal)
            .where(
                StrategySignal.action.in_(EXIT_ACTIONS),
                StrategySignal.lifecycle_id.in_(lifecycles),
                StrategySignal.validation_status.in_(("UNVALIDATED", "VALIDATION_PENDING", "VALIDATED")),
                StrategySignal.execution_enabled.is_(False),
                StrategySignal.as_of_block <= int(watermark),
            )
            .order_by(StrategySignal.as_of_block, StrategySignal.signal_id)
        ).all()
    )
    rows = without_foreign_stops(session, account_id, rows)
    newest: dict[int, StrategySignal] = {}
    for row in rows:
        current = newest.get(int(row.lifecycle_id))
        if current is None or (int(row.as_of_block), row.signal_id) >= (int(current.as_of_block), current.signal_id):
            newest[int(row.lifecycle_id)] = row
    return newest
