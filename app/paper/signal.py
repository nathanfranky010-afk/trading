"""Send one stored signal through BTRS. A rejection reserves nothing and posts no legs."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import LiquidityEstimate, SubnetLifecycle, SubnetPoolSnapshot
from app.database.models.btps import PaperAccount, PaperEntry, PaperFill, PaperOrder, PaperReservation, PaperSnapshot
from app.database.models.btss import StrategyCheckpoint, StrategySignal, StrategyVersion
from app.paper.account import post_buy, post_sell, snapshot
from app.strategy.inputs import holdings_at
from app.paper.follow import realtime_signal_is_stale
from app.paper.universe import signal_outside_universe
from app.paper.boundary import PaperAuthorization
from app.risk.decision import Decision, Policy
from app.risk.paper import PaperBook, paper
from app.strategy.registry import CONSUMER
from app.strategy.validation import strategy_allows


@dataclass(frozen=True)
class Proposal:
    reason: str
    decision: Decision | None
    reserved_rao: int
    policy_version: str | None
    execution_enabled: bool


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
    if authorization is not None:
        account = session.get(PaperAccount, account_id)
        if account is None or account.mode != authorization.mode or account.run_id != authorization.run_id:
            return Proposal("run_mismatch", None, 0, None, False)
    signal = session.get(StrategySignal, signal_id) if signal_id else None
    if signal is not None and not ignore_cursor_stale and realtime_signal_is_stale(session, account_id, signal):
        return Proposal("stale_signal", None, 0, None, False)
    current = snapshot(session, account_id)
    blocked = _blocked(session, signal, account_id)
    if blocked is not None or signal is None:
        return _persist(
            session,
            account_id,
            signal,
            requested_rao,
            evaluated_at,
            Proposal(blocked or "missing_signal", None, 0, None, False),
            authorization,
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
            Proposal("outside_universe", None, 0, None, False),
            authorization,
        )
    book = _book(
        session,
        current,
        signal,
        evaluated_at,
        requested_rao,
        returns,
        None if returns is not None else returns_provider,
    )
    decision = paper(session, policy, signal.signal_id, book, adjust_cash=False)
    if _filled(session, current.account_id, decision.decision_id):
        proposal = Proposal(decision.reason, decision, 0, decision.policy_version, False)
    elif _expired(signal, evaluated_at):
        _release(session, current.account_id, signal.signal_id, evaluated_at)
        reason = decision.reason if decision.verdict == "REJECT" else "stale"
        proposal = Proposal(reason, decision, 0, decision.policy_version, False)
    else:
        reserved = _hold(session, current.account_id, signal, decision, evaluated_at)
        if reserved and _fill(session, current.account_id, signal, decision, evaluated_at):
            proposal = Proposal(decision.reason, decision, 0, decision.policy_version, False)
        elif decision.verdict in {"APPROVE", "REDUCE"} and reserved:
            proposal = Proposal("no_quote", decision, reserved, decision.policy_version, False)
        else:
            proposal = Proposal(decision.reason, decision, reserved or 0, decision.policy_version, False)
    return _persist(session, account_id, signal, requested_rao, evaluated_at, proposal, authorization)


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
    current,
    signal: StrategySignal,
    evaluated_at: datetime,
    requested_rao: int | None,
    returns,
    returns_provider: Callable[[], tuple[Decimal, ...] | None] | None = None,
) -> PaperBook:
    held = current.alpha_rao.get(signal.lifecycle_id)
    positive = {int(lifecycle_id): int(amount) for lifecycle_id, amount in current.alpha_rao.items() if amount}
    signal_price = None if signal.reference_price_rao is None else int(signal.reference_price_rao)
    missing = [
        lifecycle_id
        for lifecycle_id in positive
        if lifecycle_id != int(signal.lifecycle_id) or signal_price is None
    ]
    spots = mark_held_spots(
        positive,
        int(signal.lifecycle_id),
        signal_price,
        held_spot_prices(session, missing, int(signal.as_of_block)),
    )
    equity = snapshot(session, current.account_id, spots).equity_tao_rao
    return PaperBook(
        evaluated_at=evaluated_at,
        requested_rao=requested_rao,
        equity_rao=equity,
        cash_rao=current.available_rao,
        held_alpha_rao=0 if held is None else held,
        peak_equity_rao=equity,
        returns=returns,
        holdings_rao=_pinned_holdings(session, current.account_id, signal.as_of_block),
        returns_provider=returns_provider,
    )


def mark_held_spots(
    held: dict[int, int],
    signal_lifecycle: int,
    signal_price: int | None,
    pool_spots: dict[int, int | None],
) -> dict[int, int | None]:
    """Price every open subnet. The signal subnet uses its reference price. The rest use the pool spot at that block."""
    spots: dict[int, int | None] = {int(lifecycle_id): None for lifecycle_id, amount in held.items() if amount}
    if signal_price is not None and int(signal_lifecycle) in spots:
        spots[int(signal_lifecycle)] = int(signal_price)
    for lifecycle_id, price in pool_spots.items():
        if lifecycle_id in spots and spots[lifecycle_id] is None and price is not None:
            spots[int(lifecycle_id)] = int(price)
    return spots


def held_spot_prices(session: Session, lifecycle_ids: list[int], block: int) -> dict[int, int]:
    """Stored spot at the signal block. A missing row stays missing. A later block is not used."""
    if not lifecycle_ids:
        return {}
    rows = session.execute(
        select(SubnetPoolSnapshot.lifecycle_id, SubnetPoolSnapshot.spot_price_rao).where(
            SubnetPoolSnapshot.block_number == int(block),
            SubnetPoolSnapshot.lifecycle_id.in_(lifecycle_ids),
        )
    ).all()
    return {int(row[0]): int(row[1]) for row in rows if row[1] is not None}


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
        return int(existing.permitted_rao)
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


def _fill(session: Session, account_id: int, signal: StrategySignal, decision: Decision, evaluated_at: datetime) -> bool:
    """Post the stored quote output. The quote size is the gross input, fee included.

    A SELL or REDUCE matches one non-stale ``alpha_to_tao`` row for this
    lifecycle at ``as_of_block`` whose ``size_rao`` equals the permitted alpha
    rao. A SELL permits every held alpha rao. A REDUCE permits the alpha rao
    worth the requested TAO rao at the stored spot, capped at the held alpha.
    A buy matches ``tao_to_alpha`` at the requested TAO rao.
    """
    if decision.permitted_rao is None:
        return False
    direction = {"BUY": "tao_to_alpha", "SELL": "alpha_to_tao", "REDUCE": "alpha_to_tao"}.get(signal.action)
    if direction is None:
        return False
    quote = session.scalars(
        select(LiquidityEstimate)
        .where(
            LiquidityEstimate.lifecycle_id == signal.lifecycle_id,
            LiquidityEstimate.block_number == signal.as_of_block,
            LiquidityEstimate.direction == direction,
            LiquidityEstimate.size_rao == decision.permitted_rao,
            LiquidityEstimate.stale.is_(False),
        )
        .limit(1)
    ).first()
    if quote is None or quote.output_rao is None:
        return False
    output = int(quote.output_rao)
    if signal.action == "BUY":
        post_buy(session, account_id, decision.decision_id, signal.lifecycle_id, decision.permitted_rao, output)
    else:
        post_sell(session, account_id, decision.decision_id, signal.lifecycle_id, decision.permitted_rao, output)
    _release(session, account_id, signal.signal_id, evaluated_at)
    return True


def _persist(
    session: Session,
    account_id: int,
    signal: StrategySignal | None,
    requested_rao: int | None,
    evaluated_at: datetime,
    proposal: Proposal,
    authorization: PaperAuthorization | None,
) -> Proposal:
    """Store one order. A repeated decision id does not add a second fill or snapshot."""
    if signal is None:
        return proposal
    key = proposal.decision.decision_id if proposal.decision is not None else signal.signal_id
    existing = session.scalar(select(PaperOrder).where(PaperOrder.account_id == account_id, PaperOrder.order_key == key))
    if existing is not None:
        return proposal
    status = "rejected"
    permitted = None if proposal.decision is None else proposal.decision.permitted_rao
    if proposal.decision is not None and _filled(session, account_id, proposal.decision.decision_id):
        status = "filled"
    elif proposal.reserved_rao:
        status = "reserved"
    order = PaperOrder(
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
            session.add(
                PaperFill(
                    order_id=order.id,
                    block_number=signal.as_of_block,
                    direction="tao_to_alpha" if entry.kind == "buy" else "alpha_to_tao",
                    size_rao=size,
                    output_rao=output,
                    fee_rao=_fee(session, signal, proposal.decision),
                    execution_enabled=False,
                )
            )
    spots = {lifecycle_id: None for lifecycle_id in snapshot(session, account_id).alpha_rao}
    if signal.reference_price_rao is not None:
        spots[signal.lifecycle_id] = int(signal.reference_price_rao)
    view = snapshot(session, account_id, spots)
    session.add(
        PaperSnapshot(
            account_id=account_id,
            order_id=order.id,
            block_number=signal.as_of_block,
            as_of=evaluated_at,
            cash_tao_rao=view.tao_rao,
            reserved_rao=view.reserved_rao,
            equity_tao_rao=view.equity_tao_rao,
            realized_tao_rao=view.realized_tao_rao,
            holdings_rao={str(lifecycle_id): amount for lifecycle_id, amount in view.alpha_rao.items()},
        )
    )
    session.flush()
    return proposal


def _fee(session: Session, signal: StrategySignal, decision: Decision) -> int | None:
    if decision.permitted_rao is None:
        return None
    direction = "tao_to_alpha" if signal.action == "BUY" else "alpha_to_tao"
    quote = session.scalars(
        select(LiquidityEstimate)
        .where(
            LiquidityEstimate.lifecycle_id == signal.lifecycle_id,
            LiquidityEstimate.block_number == signal.as_of_block,
            LiquidityEstimate.direction == direction,
            LiquidityEstimate.size_rao == decision.permitted_rao,
            LiquidityEstimate.stale.is_(False),
        )
        .limit(1)
    ).first()
    if quote is None or quote.fee_rao is None:
        return None
    return int(quote.fee_rao)


def _release(session: Session, account_id: int, signal_id: str, released_at: datetime) -> None:
    existing = session.scalar(
        select(PaperReservation).where(PaperReservation.account_id == account_id, PaperReservation.signal_id == signal_id)
    )
    if existing is not None and existing.released_at is None:
        existing.released_at = released_at
        session.flush()
