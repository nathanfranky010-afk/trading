"""Replay a stored signal into a risk decision. This module does not sign or submit."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.btbs_read import tao_reserve
from app.analytics.liquidity import MODEL_VERSION as QUOTE_MODEL, usable_output
from app.core.errors import ConfigError
from app.database.models import Block, LiquidityEstimate, MarketRegime, WhaleEvent
from app.database.models.base import whole_rao
from app.database.models.btps import PaperOrder
from app.database.models.btss import Strategy, StrategySignal, StrategyVersion
from app.paper.features import observed_spots
from app.paper.pricing import ExecutionPin, Market
from app.risk.decision import Decision, Policy, RiskRequest, decision_key, exit_alpha_rao
from app.risk.capital import CapitalPlan
from app.risk.store import record, stored_decision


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
    capital_plan: CapitalPlan | None = None
    execution_pin: ExecutionPin | None = None


def paper(
    session: Session,
    policy: Policy,
    signal_id: str,
    book: PaperBook,
    *,
    adjust_cash: bool = True,
    account_id: int | None = None,
) -> Decision:
    """Store the decision for one stored signal. An unknown id is `missing_signal`."""
    signal = session.get(StrategySignal, signal_id) if signal_id else None
    pin = book.execution_pin
    if pin is not None and (account_id is None or signal is None or pin.signal_id != signal_id
                            or pin.source_block != signal.as_of_block or pin.lifecycle_id != signal.lifecycle_id
                            or pin.netuid != signal.netuid or pin.action != signal.action):
        raise ConfigError("paper_execution_pin_mismatch")
    request = _request(session, signal, book, policy)
    if account_id is not None:
        # Old journal entries reference the unscoped id. Only the account's own
        # order can establish that this is a retry of one of those decisions.
        legacy_id = decision_key(policy, request)
        order_decision_id = session.scalar(
            select(PaperOrder.decision_id).where(PaperOrder.account_id == account_id, PaperOrder.order_key == legacy_id,
                                                PaperOrder.decision_id == legacy_id)
        )
        if order_decision_id is not None:
            previous = stored_decision(session, order_decision_id)
            if previous is None:
                raise ConfigError("missing_risk_decision")
            return previous
        request = replace(request, paper_account_id=account_id)
    return record(session, policy, request, adjust_cash=adjust_cash)


def paper_batch(session: Session, policy: Policy, orders: tuple[tuple[str, PaperBook], ...]) -> tuple[Decision, ...]:
    """Decide in order. An earlier buy reserves cash for the next one in this transaction."""
    return tuple(paper(session, policy, signal_id, book) for signal_id, book in orders)


def _request(session: Session, signal: StrategySignal | None, book: PaperBook, policy: Policy) -> RiskRequest:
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
    market = book.execution_pin or signal
    block = session.get(Block, market.as_of_block)
    if book.capital_plan is not None:
        target_mark = book.capital_plan.inputs.get("target_spot") or {}
        spot_block, spot = target_mark.get("block"), target_mark.get("spot_rao")
    elif signal.action == "BUY":
        spots = observed_spots(session, {signal.lifecycle_id}, market.as_of_block, policy.max_spot_age_blocks)
        spot_block, spot = spots.get(signal.lifecycle_id, (None, None))
    else:
        # Historical partial exits use their signal's reference for the quote size, not for marking equity.
        spot, spot_block = whole_rao(market.reference_price_rao), None
    already_open, open_positions = _positions(book.holdings_rao, signal.lifecycle_id)
    # book.requested_rao is the order size in TAO rao. An exit looks up the
    # alpha_to_tao quote at the alpha rao it will send.
    quote_size = book.requested_rao
    if signal.action in {"SELL", "REDUCE"}:
        quote_size = exit_alpha_rao(signal.action, book.requested_rao, book.held_alpha_rao, spot)
    if book.capital_plan is not None:
        quoted = book.capital_plan.inputs.get("quote") or {}
        size, output, slippage = quoted.get("size_rao"), quoted.get("output_rao"), quoted.get("slippage_rao")
    else:
        quote = order_quote(session, market, quote_size, model=QUOTE_MODEL if policy.capital is not None else None)
        size = None if quote is None else whole_rao(quote.size_rao)
        output = usable_output(quote, require_fee=policy.capital is not None or book.execution_pin is not None)
        slippage = None if quote is None else whole_rao(quote.slippage_rao)
    regime = _regime(session, market)
    coefficient, observations = _correlation(session, market)
    return RiskRequest(
        signal_id=signal.signal_id,
        signal_block=signal.as_of_block,
        expires_at=signal.expires_at,
        evaluated_at=book.evaluated_at,
        strategy="" if strategy is None else strategy.id,
        strategy_version="" if version is None else version.version,
        lifecycle_id=signal.lifecycle_id,
        netuid=signal.netuid,
        block_number=market.as_of_block,
        paper_execution_block=market.as_of_block if book.execution_pin is not None and book.execution_pin.delayed else None,
        spec_version=None if block is None else block.spec_version,
        action=signal.action,
        requested_rao=book.requested_rao,
        equity_rao=book.equity_rao,
        cash_rao=book.cash_rao,
        held_alpha_rao=book.held_alpha_rao,
        spot_rao=spot,
        spot_block=spot_block,
        reserve_tao_rao=tao_reserve(session, signal.lifecycle_id, market.as_of_block),
        quote_size_rao=size,
        quote_output_rao=output,
        quote_slippage_rao=slippage,
        capital_plan=book.capital_plan,
        cash_after_rao=None if book.capital_plan is None else book.capital_plan.inputs.get("cash_after_rao"),
        peak_equity_rao=book.peak_equity_rao,
        regime=None if regime is None else regime.label,
        correlation=coefficient,
        correlation_observations=observations,
        returns=book.returns,
        returns_provider=None if book.returns is not None else book.returns_provider,
        whale_count=_whales(session, market),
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


def order_quote(session: Session, signal: Market, requested_rao: int | None, *, model: str | None = None) -> LiquidityEstimate | None:
    if requested_rao is None:
        return None
    direction = {"BUY": "tao_to_alpha", "SELL": "alpha_to_tao", "REDUCE": "alpha_to_tao"}.get(signal.action)
    if direction is None:
        return None
    if isinstance(signal, ExecutionPin):
        quote = session.get(LiquidityEstimate, (signal.lifecycle_id, signal.as_of_block, direction, requested_rao, QUOTE_MODEL))
        return quote if signal.accepts(quote) and usable_output(quote) else None
    statement = select(LiquidityEstimate).where(
        LiquidityEstimate.lifecycle_id == signal.lifecycle_id,
        LiquidityEstimate.block_number == signal.as_of_block,
        LiquidityEstimate.direction == direction,
        LiquidityEstimate.size_rao == requested_rao,
        LiquidityEstimate.stale.is_(False),
    )
    if model is not None:
        statement = statement.where(LiquidityEstimate.model_version == model)
    return session.scalars(statement.limit(1)).first()


def _regime(session: Session, signal: Market) -> MarketRegime | None:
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


def _correlation(session: Session, signal: Market) -> tuple[Decimal | None, int | None]:
    from app.paper.universe import stored_correlation

    return stored_correlation(session, signal.lifecycle_id, signal.as_of_block)


def _whales(session: Session, signal: Market) -> int:
    count = session.scalar(
        select(func.count())
        .select_from(WhaleEvent)
        .where(WhaleEvent.lifecycle_id == signal.lifecycle_id, WhaleEvent.block_number == signal.as_of_block)
    )
    return int(count or 0)
