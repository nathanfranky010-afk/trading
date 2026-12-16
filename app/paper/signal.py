"""Send one stored signal through BTRS. A rejection reserves nothing and posts no legs."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import SubnetLifecycle
from app.analytics.liquidity import MODEL_VERSION as QUOTE_MODEL, usable_output
from app.core.errors import ConfigError
from app.database.models.btps import PaperEntry, PaperFill, PaperOrder, PaperReservation, PaperSnapshot
from app.database.models.btss import StrategyCheckpoint, StrategySignal, StrategyVersion
from app.paper.capital import account_ahead_of_signal, assess_purchase, peak_equity as _peak_equity, position_marks, quote_evidence
from app.paper.capital import held_spot_prices as held_spot_prices, mark_held_spots as mark_held_spots
from app.paper.account import AccountSnapshot, lock_account_for_posting, post_buy, post_sell, snapshot
from app.strategy.inputs import holdings_at
from app.paper.follow import realtime_signal_is_stale
from app.paper.universe import signal_outside_universe
from app.paper.boundary import PaperAuthorization
from app.paper import pricing
from app.paper.pricing import ExecutionPin, Market
from app.risk.decision import Decision, Policy, exit_alpha_rao
from app.risk.paper import PaperBook, order_quote, paper
from app.risk.capital import CAPITAL_VERSION
from app.risk.store import stored_decision
from app.strategy.registry import CONSUMER
from app.strategy.validation import strategy_allows


@dataclass(frozen=True)
class Proposal:
    reason: str
    decision: Decision | None
    reserved_rao: int
    policy_version: str | None
    execution_enabled: bool


def _bounded_wait(
    account_id: int,
    signal_id: str,
    reason: str,
    evaluated_at: datetime,
    policy_version: str | None,
    authorization: PaperAuthorization | None,
    session: Session,
    signal: StrategySignal,
    requested_rao: int | None,
    policy: Policy,
) -> Proposal:
    """Hold the queue only until the execution wait expires, then reject."""
    if not pricing.execution_wait_expired(account_id, signal_id, evaluated_at):
        return Proposal(reason, None, 0, policy_version, False)
    _release(session, account_id, signal_id, evaluated_at)
    return _persist(
        session, account_id, signal, requested_rao, evaluated_at,
        Proposal("missed_execution_window", None, 0, policy_version, False),
        authorization, policy=policy, mark_snapshot=False,
    )


def _quote_size(signal: StrategySignal, requested_rao: int | None, current: AccountSnapshot) -> int | None:
    """The quote size for this order. A capital buy is sized later, so it stays unset."""
    held = int(current.alpha_rao.get(int(signal.lifecycle_id), 0))
    if signal.action == "SELL":
        return held if held > 0 else None
    if signal.action == "REDUCE":
        from app.database.models.base import whole_rao

        return exit_alpha_rao(signal.action, requested_rao, held, whole_rao(signal.reference_price_rao))
    return requested_rao


def propose(
    session: Session,
    policy: Policy,
    account_id: int,
    signal_id: str,
    evaluated_at: datetime,
    requested_rao: int | None,
    returns: tuple[Decimal, ...] | None = None,
    *,
    authorization: PaperAuthorization | None = None,
    returns_provider: Callable[[], tuple[Decimal, ...] | None] | None = None,
    ignore_cursor_stale: bool = False,
) -> Proposal:
    """Record a risk decision. An approval fills from the stored quote and posts no second leg."""
    if authorization is not None and authorization.account_id != account_id:
        return Proposal("account_mismatch", None, 0, None, False)
    # Read the cash and holdings under the same lock used for ledger postings.
    account = lock_account_for_posting(session, account_id)
    if authorization is not None:
        if account is None or account.mode != authorization.mode or account.run_id != authorization.run_id:
            return Proposal("run_mismatch", None, 0, None, False)
    realtime = account is not None and account.mode == "REALTIME_PAPER"
    if realtime:
        evaluated_at = pricing.utc_now()
    signal = session.get(StrategySignal, signal_id) if signal_id else None
    if realtime and signal is not None:
        # A completed exit is still the same fill after the position closes or the signal expires.
        filled = session.scalar(select(PaperOrder).where(
            PaperOrder.account_id == account_id, PaperOrder.signal_id == signal_id, PaperOrder.status == "filled",
        ).order_by(PaperOrder.id).limit(1))
        if filled is not None:
            return Proposal(filled.reason, stored_decision(session, filled.decision_id), 0, filled.policy_version, False)
    if signal is not None and signal.action == "BUY":
        previous = _previous_sized_buy(session, policy, account_id, signal, evaluated_at)
        if previous is not None:
            return previous
    if signal is not None and not ignore_cursor_stale and realtime_signal_is_stale(session, account_id, signal):
        return Proposal("stale_signal", None, 0, None, False)
    current = snapshot(session, account_id)
    valuation = None if policy.capital is None else policy.capital.valuation
    if valuation is not None and signal is not None and signal.action == "BUY":
        requested_rao = None  # No fixed-size request before validation and sizing.
    policy_version = policy.version if valuation is not None else None
    blocked = _blocked(session, signal, account_id)
    if blocked is not None or signal is None:
        return _persist(
            session,
            account_id,
            signal,
            requested_rao,
            evaluated_at,
            Proposal(blocked or "missing_signal", None, 0, policy_version, False),
            authorization,
            policy=policy, mark_snapshot=not realtime,
        )
    if signal.action not in {"SELL", "REDUCE"} and signal_outside_universe(
        session, signal.lifecycle_id, signal.as_of_block
    ):
        return _persist(
            session,
            account_id,
            signal,
            requested_rao,
            evaluated_at,
            Proposal("outside_universe", None, 0, policy_version, False),
            authorization,
            policy=policy, mark_snapshot=not realtime,
        )
    market = signal
    if realtime:
        market, reason = pricing.execution_market(
            session, account, signal, observed_at=evaluated_at, max_spot_age=policy.max_spot_age_blocks,
        )
        if market is not None and market.delayed:
            if signal.action == "BUY" and valuation is not None:
                pinned = market

                def size_at(header, pinned=pinned):
                    moved = replace(
                        pinned,
                        as_of_block=int(header.block_number),
                        as_of=header.block_time,
                        block_hash=header.block_hash,
                    )
                    plan, needed = assess_purchase(
                        session, account_id, moved, policy, current=current, evaluated_at=evaluated_at,
                    )
                    if plan.size_rao:
                        return int(plan.size_rao)
                    if needed:
                        return int(needed[0].size_rao)
                    return None

                market = pricing.align_buy_to_stored_quote(session, pinned, size_at)
            else:
                market = pricing.prefer_stored_quote(
                    session, market, max_spot_age=policy.max_spot_age_blocks,
                    size_rao=_quote_size(signal, requested_rao, current),
                )
        if market is not None:
            from app.realtime.paper_wake import paper_notify_enabled, quote_follows_decision

            if paper_notify_enabled() and not quote_follows_decision(market.as_of_block, signal.as_of_block):
                market = None
                reason = "awaiting_execution_block"
            else:
                from app.realtime.latency import note

                note(int(signal.as_of_block), "quoted")
        if market is None:
            refusal = Proposal(reason, None, 0, policy_version, False)
            if reason == "awaiting_execution_block":
                return _bounded_wait(
                    account_id, signal_id, reason, evaluated_at, policy_version, authorization,
                    session, signal, requested_rao, policy,
                )
            if reason in {"stale", "missed_execution_window"}:
                _release(session, account_id, signal_id, evaluated_at)
            return _persist(session, account_id, signal, requested_rao, evaluated_at, refusal, authorization,
                            policy=policy, mark_snapshot=False)
        if account_ahead_of_signal(session, account_id, market.as_of_block, evaluated_at):
            return _persist(session, account_id, signal, requested_rao, evaluated_at,
                            Proposal("account_ahead_of_signal", None, 0, policy_version, False),
                            authorization, policy=policy, mark_snapshot=False)
        if market.delayed and signal.action == "BUY" and signal_outside_universe(session, signal.lifecycle_id, market.as_of_block):
            return _persist(session, account_id, signal, requested_rao, evaluated_at,
                            Proposal("outside_universe", None, 0, policy_version, False),
                            authorization, policy=policy, mark_snapshot=False)
        if market.delayed and returns is None:
            from app.paper.features import spot_returns

            returns_provider = lambda: spot_returns(session, market.lifecycle_id, market.as_of_block)
    book = _book(
        session,
        current,
        int(account.initial_tao_rao),
        market,
        evaluated_at,
        requested_rao,
        returns,
        None if returns is not None else returns_provider,
        policy,
    )
    if isinstance(market, ExecutionPin) and market.delayed:
        if book.capital_plan is not None:
            waiting = book.capital_plan.reason in {"no_quote", "missing_mark"}
        else:
            size = requested_rao if signal.action == "BUY" else exit_alpha_rao(
                signal.action, requested_rao, book.held_alpha_rao, market.reference_price_rao,
            )
            waiting = size is not None and order_quote(session, market, size) is None
        if waiting:
            # Do not memoize a rejected risk decision before the quote collector can deliver.
            return _bounded_wait(
                account_id, signal_id, "awaiting_execution_quote", evaluated_at, policy_version,
                authorization, session, signal, requested_rao, policy,
            )
    decision = paper(session, policy, signal.signal_id, book, account_id=account_id)
    receipt = None
    if isinstance(market, ExecutionPin):
        evaluated_at = pricing.utc_now()  # Admission must still be timely after sizing and risk checks.
    if _filled(session, current.account_id, decision.decision_id):
        proposal = Proposal(decision.reason, decision, 0, decision.policy_version, False)
    elif isinstance(market, ExecutionPin) and not pricing.admits(session, market, evaluated_at):
        _release(session, current.account_id, signal.signal_id, evaluated_at)
        if market.delayed and evaluated_at - market.as_of > pricing.max_fill_age():
            return _bounded_wait(
                account_id, signal_id, "awaiting_execution_block", evaluated_at, policy_version,
                authorization, session, signal, requested_rao, policy,
            )
        proposal = Proposal("missed_execution_window", decision, 0, decision.policy_version, False)
    elif _expired(signal, evaluated_at):
        _release(session, current.account_id, signal.signal_id, evaluated_at)
        reason = decision.reason if decision.verdict == "REJECT" else "stale"
        proposal = Proposal(reason, decision, 0, decision.policy_version, False)
    else:
        reserved = _hold(session, current.account_id, signal, decision, evaluated_at)
        receipt = _fill(session, current.account_id, signal, market, decision, evaluated_at) if reserved else None
        if receipt is not None:
            proposal = Proposal(decision.reason, decision, 0, decision.policy_version, False)
        elif reserved and isinstance(market, ExecutionPin) and market.delayed:
            # A saved decision without a usable receipt cannot tie up cash or settle on a later block.
            _release(session, current.account_id, signal.signal_id, evaluated_at)
            proposal = Proposal("unusable_execution_receipt", decision, 0, decision.policy_version, False)
        elif decision.verdict in {"APPROVE", "REDUCE"} and reserved:
            proposal = Proposal("no_quote", decision, reserved, decision.policy_version, False)
        else:
            proposal = Proposal(decision.reason, decision, reserved or 0, decision.policy_version, False)
    return _persist(
        session, account_id, signal, decision.requested_rao, evaluated_at, proposal, authorization,
        equity_before_tao_rao=book.equity_rao,
        policy=policy, market=market, receipt=receipt,
    )


def _previous_sized_buy(
    session: Session, policy: Policy, account_id: int, signal: StrategySignal, evaluated_at: datetime,
) -> Proposal | None:
    """A policy change cannot settle or reauthorize an already evaluated BUY."""
    lookup = select(PaperOrder).where(
        PaperOrder.account_id == account_id, PaperOrder.signal_id == signal.signal_id,
        PaperOrder.action == "BUY", PaperOrder.decision_id.is_not(None),
    )
    if policy.capital is None:
        # Fixed-to-fixed retries retain their existing rules.
        lookup = lookup.where(PaperOrder.policy_version.startswith(CAPITAL_VERSION + ":"))
    order = session.scalars(lookup.order_by(PaperOrder.id).limit(1)).first()
    if order is None:
        return None
    decision = stored_decision(session, order.decision_id)
    if decision is None:
        raise ConfigError("missing_risk_decision")
    reserved = 0
    if order.status == "reserved":
        hold = session.scalar(select(PaperReservation).where(
            PaperReservation.account_id == account_id, PaperReservation.decision_id == decision.decision_id,
            PaperReservation.released_at.is_(None),
        ))
        if hold is not None:
            if evaluated_at >= hold.expires_at:
                _release(session, account_id, signal.signal_id, evaluated_at)
                return Proposal("stale", decision, 0, decision.policy_version, False)
            reserved = int(hold.permitted_rao)
    return Proposal(order.reason, decision, reserved, decision.policy_version, False)


def _blocked(session: Session, signal: StrategySignal | None, account_id: int | None = None) -> str | None:
    if signal is None:
        return "missing_signal"
    if signal.validation_status == "REVOKED":
        return "revoked"
    if signal.validation_status == "REJECTED":
        return "rejected"
    if signal.validation_status == "EXPIRED":
        return "expired"
    if signal.validation_status != "VALIDATED":
        return "unvalidated"
    if signal.action in {"SELL", "REDUCE"} and account_id is not None and not _still_held(session, account_id, signal):
        return "position_closed"
    if account_id is not None:
        from app.paper.policy_validate import reversion_stop_from_other_version

        if reversion_stop_from_other_version(session, account_id, signal):
            return "other_strategy_stop"
    version = session.get(StrategyVersion, signal.version_id)
    if version is None:
        return "missing_strategy"
    if strategy_allows(session, version.id) is not None and not _opened_by_approved(session, account_id, signal):
        return "unapproved_strategy"
    checkpoint = session.get(StrategyCheckpoint, CONSUMER)
    if checkpoint is None or checkpoint.watermark_block is None:
        return "no_strategy_checkpoint"
    if signal.as_of_block > checkpoint.watermark_block:
        return "beyond_checkpoint"
    lifecycle = session.get(SubnetLifecycle, signal.lifecycle_id)
    if lifecycle is None or lifecycle.netuid != signal.netuid:
        return "subnet_mismatch"
    if account_id is None or checkpoint.watermark_block is None:
        return None
    from app.paper.churn import buy_on_cooldown, exit_waiting

    now_block = int(checkpoint.watermark_block)
    if signal.action in {"SELL", "REDUCE"} and exit_waiting(session, account_id, signal, now_block):
        return "min_hold"
    if signal.action == "BUY" and buy_on_cooldown(session, account_id, signal, now_block):
        return "reentry_cooldown"
    return None


def _still_held(session: Session, account_id: int, signal: StrategySignal) -> bool:
    from app.paper.policy_validate import held_lifecycle_ids

    return int(signal.lifecycle_id) in held_lifecycle_ids(session, account_id)


def _opened_by_approved(session: Session, account_id: int | None, signal: StrategySignal) -> bool:
    """An exit of a held lifecycle whose opening buy version is still APPROVED."""
    if account_id is None or signal.action not in {"SELL", "REDUCE"}:
        return False
    from app.paper.policy_validate import exit_opened_by_approved

    return exit_opened_by_approved(session, account_id, int(signal.lifecycle_id))


def _book(
    session: Session,
    current: AccountSnapshot,
    opening_rao: int,
    signal: Market,
    evaluated_at: datetime,
    requested_rao: int | None,
    returns,
    returns_provider: Callable[[], tuple[Decimal, ...] | None] | None = None,
    policy: Policy | None = None,
) -> PaperBook:
    method = policy.capital.valuation if policy is not None and policy.capital is not None else None
    plan = None
    if policy is not None and policy.capital is not None and signal.action == "BUY":
        plan, _ = assess_purchase(session, current.account_id, signal, policy, current=current, evaluated_at=evaluated_at)
        equity = plan.inputs.get("equity_rao")
        peak = plan.inputs.get("peak_rao")
        requested_rao = plan.target_rao
    else:
        equity = _marked_snapshot(session, current, signal, policy).equity_tao_rao
        peak = _peak_equity(session, current.account_id, signal.as_of_block, evaluated_at, opening_rao, equity, method or "spot")
    return PaperBook(
        evaluated_at=evaluated_at,
        requested_rao=requested_rao,
        equity_rao=equity,
        cash_rao=current.available_rao,
        held_alpha_rao=current.alpha_rao.get(signal.lifecycle_id, 0),
        peak_equity_rao=peak,
        returns=returns,
        holdings_rao=_pinned_holdings(session, current.account_id, signal.as_of_block),
        returns_provider=returns_provider,
        capital_plan=plan,
        execution_pin=signal if isinstance(signal, ExecutionPin) else None,
    )


def _marked_snapshot(session: Session, current: AccountSnapshot, signal: Market, policy: Policy | None) -> AccountSnapshot:
    policy = policy or Policy()
    method = None if policy.capital is None else policy.capital.valuation
    marks = position_marks(session, current, signal, method, max_age=policy.max_spot_age_blocks)
    return replace(current, equity_tao_rao=marks.equity(current.tao_rao))


def _pinned_holdings(session: Session, account_id: int, block: int) -> dict[int, int]:
    """Latest snapshot at or before the signal block. A later snapshot is not a holding."""
    row = session.scalars(
        select(PaperSnapshot)
        .where(
            PaperSnapshot.account_id == account_id,
            PaperSnapshot.block_number.is_not(None),
            PaperSnapshot.block_number <= block,
        )
        .order_by(PaperSnapshot.block_number.desc(), PaperSnapshot.id.desc())
        .limit(1)
    ).first()
    if row is None:
        return {}
    book = holdings_at(((row.block_number, dict(row.holdings_rao or {})),), block)
    return {} if book.alpha_rao_by_lifecycle is None else book.alpha_rao_by_lifecycle


def _hold(session: Session, account_id: int, signal: StrategySignal, decision: Decision, evaluated_at: datetime) -> int | None:
    existing = session.scalar(
        select(PaperReservation).where(PaperReservation.account_id == account_id, PaperReservation.signal_id == signal.signal_id)
    )
    if _expired(signal, evaluated_at):
        if existing is not None and existing.released_at is None:
            existing.released_at = evaluated_at
            session.flush()
        return None
    if decision.verdict not in {"APPROVE", "REDUCE"} or decision.permitted_rao is None or signal.expires_at is None:
        return 0
    if existing is not None:
        if existing.decision_id == decision.decision_id and existing.released_at is None:
            return int(existing.permitted_rao)
        return 0
    session.add(
        PaperReservation(
            account_id=account_id,
            signal_id=signal.signal_id,
            decision_id=decision.decision_id,
            policy_version=decision.policy_version,
            permitted_rao=decision.permitted_rao,
            expires_at=signal.expires_at,
        )
    )
    session.flush()
    return decision.permitted_rao


def _expired(signal: StrategySignal, evaluated_at: datetime) -> bool:
    return signal.expires_at is not None and evaluated_at >= signal.expires_at


def _filled(session: Session, account_id: int, decision_id: str) -> bool:
    return (
        session.scalar(
            select(PaperEntry.id).where(
                PaperEntry.account_id == account_id,
                PaperEntry.ref == decision_id,
                PaperEntry.kind.in_(("buy", "sell")),
            )
        )
        is not None
    )


def _fill(session: Session, account_id: int, signal: StrategySignal, market: Market, decision: Decision,
          evaluated_at: datetime) -> dict | None:
    """Post the stored quote output. The quote size is the gross input, fee included.

    A SELL or REDUCE matches one non-stale ``alpha_to_tao`` row for this
    lifecycle at ``as_of_block`` whose ``size_rao`` equals the permitted alpha
    rao. A SELL permits every held alpha rao. A REDUCE permits the alpha rao
    worth the requested TAO rao at the stored spot, capped at the held alpha.
    A buy matches ``tao_to_alpha`` at the requested TAO rao.
    """
    if decision.permitted_rao is None:
        return None
    if decision.capital_inputs is not None:
        # Settle the very quote that passed the impact check, even if another model
        # or a concurrent refresh now exists at the same block and size.
        quote = decision.capital_inputs.get("quote")
        if not isinstance(quote, dict) or signal.action != "BUY":
            return None
        if isinstance(market, ExecutionPin) and not market.accepts_buy_receipt(quote, decision.permitted_rao):
            return None
        if quote.get("size_rao") != decision.permitted_rao or quote.get("block") != market.as_of_block:
            return None
        output = quote["output_rao"]
    else:
        model = QUOTE_MODEL if isinstance(market, ExecutionPin) or decision.policy_version.startswith(CAPITAL_VERSION + ":") else None
        row = order_quote(session, market, decision.permitted_rao, model=model)
        output = usable_output(row, require_fee=model is not None)
        if output is None or (signal.action == "BUY" and output == 0):
            return None
        quote = quote_evidence(row)
    if signal.action == "BUY":
        post_buy(session, account_id, decision.decision_id, signal.lifecycle_id, decision.permitted_rao, output)
    else:
        post_sell(session, account_id, decision.decision_id, signal.lifecycle_id, decision.permitted_rao, output)
    _release(session, account_id, signal.signal_id, evaluated_at)
    return quote


def _persist(
    session: Session,
    account_id: int,
    signal: StrategySignal | None,
    requested_rao: int | None,
    evaluated_at: datetime,
    proposal: Proposal,
    authorization: PaperAuthorization | None,
    *,
    policy: Policy,
    equity_before_tao_rao: int | None = None,
    market: Market | None = None,
    receipt: dict | None = None,
    mark_snapshot: bool = True,
) -> Proposal:
    """Store one order. A repeated decision id does not add a second fill or snapshot."""
    if signal is None:
        return proposal
    market = signal if market is None else market
    key = proposal.decision.decision_id if proposal.decision is not None else signal.signal_id
    existing = session.scalar(select(PaperOrder).where(PaperOrder.account_id == account_id, PaperOrder.order_key == key))
    if existing is not None and (existing.status != "reserved" or receipt is None):
        return proposal
    status = "rejected"
    permitted = None if proposal.decision is None else proposal.decision.permitted_rao
    if proposal.decision is not None and _filled(session, account_id, proposal.decision.decision_id):
        status = "filled"
    elif proposal.reserved_rao:
        status = "reserved"
    order = existing or PaperOrder(
        account_id=account_id,
        order_key=key,
        signal_id=signal.signal_id,
        decision_id=None if proposal.decision is None else proposal.decision.decision_id,
        policy_version=proposal.policy_version,
        status=status,
        action=signal.action,
        reason=proposal.reason,
        requested_rao=requested_rao,
        permitted_rao=permitted,
        mode=None if authorization is None else authorization.mode,
        run_id=None if authorization is None else authorization.run_id,
        execution_enabled=False,
    )
    if existing is not None:
        # A same-decision retry can settle a fixed-size hold. Keep one order and attach its actual receipt.
        order.status, order.reason = status, proposal.reason
    session.add(order)
    session.flush()
    if status == "filled" and proposal.decision is not None:
        entry = session.scalar(
            select(PaperEntry).where(
                PaperEntry.account_id == account_id,
                PaperEntry.ref == proposal.decision.decision_id,
                PaperEntry.kind.in_(("buy", "sell")),
            )
        )
        if entry is not None:
            size = entry.tao_rao if entry.kind == "buy" else entry.alpha_rao
            output = entry.alpha_rao if entry.kind == "buy" else entry.tao_rao
            from app.realtime.latency import note

            note(int(signal.as_of_block), "filled")
            session.add(
                PaperFill(
                    order_id=order.id,
                    block_number=market.as_of_block,
                    direction="tao_to_alpha" if entry.kind == "buy" else "alpha_to_tao",
                    size_rao=size,
                    output_rao=output,
                    fee_rao=None if receipt is None else receipt["fee_rao"],
                    execution_evidence=(market.evidence(receipt["quoted_at"], evaluated_at)
                                        if isinstance(market, ExecutionPin) and receipt is not None else None),
                    execution_enabled=False,
                )
            )
    valuation_method = None if policy.capital is None else policy.capital.valuation
    if not mark_snapshot or (
        valuation_method is not None and status == "rejected" and account_ahead_of_signal(session, account_id, market.as_of_block, evaluated_at)
    ):
        # The refusal is evidence; publishing tomorrow's holdings as yesterday's mark is not.
        return proposal
    view = _marked_snapshot(session, snapshot(session, account_id), market, policy)
    session.add(
        PaperSnapshot(
            account_id=account_id,
            order_id=order.id,
            block_number=market.as_of_block,
            as_of=evaluated_at,
            cash_tao_rao=view.tao_rao,
            reserved_rao=view.reserved_rao,
            equity_tao_rao=view.equity_tao_rao,
            equity_before_tao_rao=equity_before_tao_rao,
            valuation_method=valuation_method,
            realized_tao_rao=view.realized_tao_rao,
            holdings_rao={str(lifecycle_id): amount for lifecycle_id, amount in view.alpha_rao.items()},
        )
    )
    session.flush()
    return proposal


def _release(session: Session, account_id: int, signal_id: str, released_at: datetime) -> None:
    existing = session.scalar(
        select(PaperReservation).where(PaperReservation.account_id == account_id, PaperReservation.signal_id == signal_id)
    )
    if existing is not None and existing.released_at is None:
        existing.released_at = released_at
        session.flush()
