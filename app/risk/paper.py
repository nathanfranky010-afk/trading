"""Replay a stored signal into a risk decision. This module does not sign or submit."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.btbs_read import tao_reserve
from app.database.models import Block, LiquidityEstimate, MarketRegime, WhaleEvent
from app.database.models.btss import Strategy, StrategySignal, StrategyVersion
from app.risk.decision import Decision, Policy, RiskRequest, exit_alpha_rao
from app.risk.store import record


@dataclass(frozen=True)
class PaperBook:
    """Account figures supplied by the caller. A missing figure stays missing."""

    evaluated_at: datetime
    requested_rao: int | None
    equity_rao: int | None
    cash_rao: int | None
    held_alpha_rao: int | None
    peak_equity_rao: int | None
    returns: tuple[Decimal, ...] | None
    holdings_rao: dict[int, int] | None = None
    returns_provider: Callable[[], tuple[Decimal, ...] | None] | None = None


def paper(session: Session, policy: Policy, signal_id: str, book: PaperBook, *, adjust_cash: bool = True) -> Decision:
    """Store the decision for one stored signal. An unknown id is `missing_signal`."""
    signal = session.get(StrategySignal, signal_id) if signal_id else None
    return record(session, policy, _request(session, signal, book), adjust_cash=adjust_cash)


def paper_batch(session: Session, policy: Policy, orders: tuple[tuple[str, PaperBook], ...]) -> tuple[Decision, ...]:
    """Decide in order. An earlier buy reserves cash for the next one in this transaction."""
    return tuple(paper(session, policy, signal_id, book) for signal_id, book in orders)


def _request(session: Session, signal: StrategySignal | None, book: PaperBook) -> RiskRequest:
    if signal is None:
        return RiskRequest(
            signal_id=None,
            signal_block=None,
            expires_at=None,
            evaluated_at=book.evaluated_at,
            strategy="",
            strategy_version="",
            lifecycle_id=0,
            netuid=0,
            block_number=0,
            spec_version=None,
            action="BUY",
            requested_rao=book.requested_rao,
            equity_rao=book.equity_rao,
            cash_rao=book.cash_rao,
            held_alpha_rao=book.held_alpha_rao,
            spot_rao=None,
            reserve_tao_rao=None,
            quote_size_rao=None,
            quote_output_rao=None,
            peak_equity_rao=book.peak_equity_rao,
            returns=book.returns,
            execution_enabled=False,
        )
    version = session.get(StrategyVersion, signal.version_id)
    strategy = session.get(Strategy, version.strategy_id) if version is not None else None
    block = session.get(Block, signal.as_of_block)
    spot = None if signal.reference_price_rao is None else int(signal.reference_price_rao)
    already_open, open_positions = _positions(book.holdings_rao, signal.lifecycle_id)
    # book.requested_rao is the order size in TAO rao. An exit looks up the
    # alpha_to_tao quote at the alpha rao it will send.
    quote_size = book.requested_rao
    if signal.action in {"SELL", "REDUCE"}:
        quote_size = exit_alpha_rao(signal.action, book.requested_rao, book.held_alpha_rao, spot)
    quote = _quote(session, signal, quote_size)
    regime = _regime(session, signal)
    coefficient, observations = _correlation(session, signal)
    return RiskRequest(
        signal_id=signal.signal_id,
        signal_block=signal.as_of_block,
        expires_at=signal.expires_at,
        evaluated_at=book.evaluated_at,
        strategy="" if strategy is None else strategy.id,
        strategy_version="" if version is None else version.version,
        lifecycle_id=signal.lifecycle_id,
        netuid=signal.netuid,
        block_number=signal.as_of_block,
        spec_version=None if block is None else block.spec_version,
        action=signal.action,
        requested_rao=book.requested_rao,
        equity_rao=book.equity_rao,
        cash_rao=book.cash_rao,
        held_alpha_rao=book.held_alpha_rao,
        spot_rao=spot,
        spot_block=signal.as_of_block if spot is not None else None,
        reserve_tao_rao=tao_reserve(session, signal.lifecycle_id, signal.as_of_block),
        quote_size_rao=None if quote is None else int(quote.size_rao),
        quote_output_rao=None if quote is None or quote.output_rao is None else int(quote.output_rao),
        quote_slippage_rao=None if quote is None or quote.slippage_rao is None else int(quote.slippage_rao),
        peak_equity_rao=book.peak_equity_rao,
        regime=None if regime is None else regime.label,
        correlation=coefficient,
        correlation_observations=observations,
        returns=book.returns,
        returns_provider=None if book.returns is not None else book.returns_provider,
        whale_count=_whales(session, signal),
        execution_enabled=False,
        open_positions=open_positions,
        lifecycle_already_open=already_open,
    )


def _positions(holdings: dict[int, int] | None, lifecycle_id: int) -> tuple[bool, int | None]:
    """Holdings at the pinned block. No book leaves the position count unset."""
    if holdings is None:
        return False, None
    open_ids = {key for key, amount in holdings.items() if amount > 0}
    return lifecycle_id in open_ids, len(open_ids)


def _quote(session: Session, signal: StrategySignal, requested_rao: int | None) -> LiquidityEstimate | None:
    if requested_rao is None:
        return None
    direction = {"BUY": "tao_to_alpha", "SELL": "alpha_to_tao", "REDUCE": "alpha_to_tao"}.get(signal.action)
    if direction is None:
        return None
    return session.scalars(
        select(LiquidityEstimate)
        .where(
            LiquidityEstimate.lifecycle_id == signal.lifecycle_id,
            LiquidityEstimate.block_number == signal.as_of_block,
            LiquidityEstimate.direction == direction,
            LiquidityEstimate.size_rao == requested_rao,
            LiquidityEstimate.stale.is_(False),
        )
        .limit(1)
    ).first()


def _regime(session: Session, signal: StrategySignal) -> MarketRegime | None:
    return session.scalars(
        select(MarketRegime)
        .where(
            MarketRegime.scope == "subnet",
            MarketRegime.lifecycle_id == signal.lifecycle_id,
            MarketRegime.as_of_block <= signal.as_of_block,
        )
        .order_by(MarketRegime.as_of_block.desc())
        .limit(1)
    ).first()


def _correlation(session: Session, signal: StrategySignal) -> tuple[Decimal | None, int | None]:
    from app.paper.universe import stored_correlation

    return stored_correlation(session, signal.lifecycle_id, signal.as_of_block)


def _whales(session: Session, signal: StrategySignal) -> int:
    count = session.scalar(
        select(func.count())
        .select_from(WhaleEvent)
        .where(WhaleEvent.lifecycle_id == signal.lifecycle_id, WhaleEvent.block_number == signal.as_of_block)
    )
    return int(count or 0)
