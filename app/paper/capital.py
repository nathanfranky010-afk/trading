"""Load a paper capital decision at its signal block. Quote planning uses these same reads."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from fractions import Fraction

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.analytics.liquidity import MODEL_VERSION, observed_impact, usable_output
from app.api.btbs_read import tao_reserve
from app.backtesting.execution.runtime_quote import QuoteRequest
from app.database.models import LiquidityEstimate, SubnetCorrelation, SubnetLifecycle, SubnetPoolSnapshot
from app.database.models.base import RAO_PER_TAO, whole_rao
from app.database.models.btps import PaperAccount, PaperOrder, PaperReservation, PaperSnapshot
from app.database.models.btss import StrategySignal
from app.paper.account import AccountSnapshot, snapshot
from app.paper.features import observed_spots
from app.paper.pricing import ExecutionPin, Market
from app.paper.universe import BASIS, METHOD, WINDOW
from app.risk.capital import CapitalPlan, decimal_text, purchase_plan
from app.risk.decision import MIN_CORRELATION_OBSERVATIONS, Policy


@dataclass
class Marks:
    values: dict[int, int | None]
    sources: dict
    needed: list[QuoteRequest]

    def equity(self, cash_rao: int) -> int | None:
        if any(value is None for value in self.values.values()):
            return None
        return cash_rao + sum(self.values.values())


def _active_lifecycles(session: Session, lifecycles: set[int], block: int) -> dict[int, int]:
    rows = session.execute(select(SubnetLifecycle.id, SubnetLifecycle.netuid).where(
        SubnetLifecycle.id.in_(lifecycles), SubnetLifecycle.first_seen_block <= block,
        SubnetLifecycle.registered_at_block <= block,
        or_(SubnetLifecycle.ended_block.is_(None), SubnetLifecycle.ended_block > block),
    ))
    return dict(rows.all())


def position_marks(
    session: Session, current: AccountSnapshot, signal: Market, method: str | None,
    *, max_age: int, active: dict[int, int] | None = None, spots: dict[int, tuple[int, int | None]] | None = None,
) -> Marks:
    held = current.alpha_rao
    result = Marks({}, {}, [])
    if not held:
        return result
    block = int(signal.as_of_block)
    # Netuids can be reused. Only mark or quote the generation actually held.
    if active is None:
        active = _active_lifecycles(session, set(held), block)
    for life in held.keys() - active.keys():
        result.values[life] = None
        result.sources[str(life)] = {"held_alpha_rao": held[life], "reason": "inactive_lifecycle"}
    held = {life: amount for life, amount in held.items() if life in active}
    if method in {None, "spot"}:
        if spots is None:
            spots = observed_spots(session, set(held), block, max_age)
        for life, amount in held.items():
            height, price = spots.get(life, (None, None))
            result.values[life] = None if price is None else amount * price // RAO_PER_TAO
            result.sources[str(life)] = {"held_alpha_rao": amount, "spot_rao": price, "block": height}
            if price is None:
                result.sources[str(life)]["reason"] = "missing_or_stale_spot" if height is None else "invalid_spot"
        return result
    assert method == "net_liquidation"
    for life, amount in held.items():
        quote = session.get(LiquidityEstimate, (life, block, "alpha_to_tao", amount, MODEL_VERSION))
        if isinstance(signal, ExecutionPin) and not signal.accepts(quote):
            quote = None
        value = usable_output(quote)
        if value is None:
            result.needed.append(QuoteRequest(life, active[life], block, "alpha_to_tao", amount))
        result.values[life] = value
        result.sources[str(life)] = {"held_alpha_rao": amount, "quote": None if quote is None else quote_evidence(quote)}
    return result


def quote_evidence(quote: LiquidityEstimate) -> dict:
    impact = observed_impact(quote.price_impact)
    return {
        "lifecycle_id": quote.lifecycle_id, "block": quote.block_number, "direction": quote.direction,
        "size_rao": whole_rao(quote.size_rao), "model": quote.model_version, "stale": quote.stale,
        "output_rao": whole_rao(quote.output_rao), "fee_rao": whole_rao(quote.fee_rao),
        "slippage_rao": whole_rao(quote.slippage_rao),
        "price_impact": None if impact is None else decimal_text(impact),
        "quoted_at": None if quote.quoted_at is None else quote.quoted_at.isoformat(),
    }


def _pending_buys(session: Session, account_id: int) -> dict[int, int]:
    rows = session.execute(
        select(StrategySignal.lifecycle_id, func.sum(PaperReservation.permitted_rao))
        .join(PaperReservation, PaperReservation.signal_id == StrategySignal.signal_id)
        .where(PaperReservation.account_id == account_id, PaperReservation.released_at.is_(None), StrategySignal.action == "BUY")
        .group_by(StrategySignal.lifecycle_id)
    )
    return {life: int(total) for life, total in rows}


def _pair_evidence(session: Session, target: int, peers: set[int], block: int) -> tuple[dict, dict]:
    if not peers:
        return {}, {}
    pairs = session.scalars(select(SubnetCorrelation).where(
        SubnetCorrelation.as_of_block <= block, SubnetCorrelation.basis == BASIS,
        SubnetCorrelation.method == METHOD, SubnetCorrelation.window == WINDOW,
        or_((SubnetCorrelation.lifecycle_a == target) & SubnetCorrelation.lifecycle_b.in_(peers),
            (SubnetCorrelation.lifecycle_b == target) & SubnetCorrelation.lifecycle_a.in_(peers)),
    ).distinct(SubnetCorrelation.lifecycle_a, SubnetCorrelation.lifecycle_b).order_by(
        SubnetCorrelation.lifecycle_a, SubnetCorrelation.lifecycle_b, SubnetCorrelation.as_of_block.desc(),
    ))
    coefficients, evidence = {}, {}
    for row in pairs:
        peer = row.lifecycle_b if row.lifecycle_a == target else row.lifecycle_a
        coefficients[peer] = row.coefficient if (row.observations or 0) >= MIN_CORRELATION_OBSERVATIONS else None
        evidence[str(peer)] = {"block": row.as_of_block, "observations": row.observations, "model": row.model_version}
    return coefficients, evidence


def account_ahead_of_signal(session: Session, account_id: int, block: int, when: datetime) -> bool:
    later_fill = select(PaperSnapshot.id).join(PaperOrder, PaperOrder.id == PaperSnapshot.order_id).where(
        PaperSnapshot.account_id == account_id, PaperOrder.status == "filled",
        or_(PaperSnapshot.block_number > block, PaperSnapshot.as_of > when),
    )
    later_reservation = select(PaperReservation.id).join(
        StrategySignal, StrategySignal.signal_id == PaperReservation.signal_id,
    ).where(
        PaperReservation.account_id == account_id, PaperReservation.released_at.is_(None),
        StrategySignal.action == "BUY", or_(StrategySignal.as_of_block > block, StrategySignal.as_of > when),
    )
    return bool(session.scalar(select(or_(later_fill.exists(), later_reservation.exists()))))


def assess_purchase(
    session: Session, account_id: int, signal: Market, policy: Policy, *,
    current: AccountSnapshot | None = None, evaluated_at: datetime | None = None,
) -> tuple[CapitalPlan, list[QuoteRequest]]:
    """Preview for quote collection; authorization recomputes under the ledger's account lock."""
    limits = policy.capital
    assert limits is not None and signal.action == "BUY"
    block, target = int(signal.as_of_block), int(signal.lifecycle_id)
    when = evaluated_at or (signal.observed_at if isinstance(signal, ExecutionPin) else signal.as_of)
    metadata = {"block": block, "evaluated_at": when.isoformat(), "policy_version": policy.version, "valuation": limits.valuation}
    if account_ahead_of_signal(session, account_id, block, when):
        return CapitalPlan(None, None, "account_ahead_of_signal", None, metadata), []
    current = current or snapshot(session, account_id)
    active = _active_lifecycles(session, set(current.alpha_rao) | {target}, block)
    if active.get(target) != signal.netuid:
        return CapitalPlan(None, None, "inactive_lifecycle", None, metadata), []
    opening = int(session.get(PaperAccount, account_id).initial_tao_rao)
    spot_ids = set(active) if limits.valuation == "spot" else {target}
    spots = observed_spots(session, spot_ids, block, policy.max_spot_age_blocks)
    height, price = spots.get(target, (None, None))
    metadata.update(mark_source="pool-block-v1", target_spot={"block": height, "spot_rao": price})
    marks = position_marks(session, current, signal, limits.valuation, active=active, spots=spots, max_age=policy.max_spot_age_blocks)
    equity = marks.equity(current.tao_rao)
    peak = peak_equity(session, account_id, block, when, opening, equity, limits.valuation)
    pending = _pending_buys(session, account_id)
    pairs, observations = _pair_evidence(session, target, (set(marks.values) | set(pending)) - {target}, block)
    plan = purchase_plan(
        limits, initial_rao=opening, cash_rao=current.tao_rao, reserved_rao=current.reserved_rao,
        values=marks.values, pending=pending, correlations=pairs, lifecycle_id=target,
        pool_rao=tao_reserve(session, target, block), peak_rao=peak,
        risk=policy.risk_budget, stop=policy.stop_distance,
    )
    plan.inputs.update(metadata, marks=marks.sources, pair_observations=observations)
    if plan.reason is not None:
        return plan, marks.needed
    if price is None:
        return replace(plan, reason="missing_mark", size_rao=None), []
    size = plan.size_rao
    assert size is not None
    exact = session.get(LiquidityEstimate, (target, block, "tao_to_alpha", size, MODEL_VERSION))
    plan.inputs["ceiling_quote"] = None if exact is None else quote_evidence(exact)
    if exact is None or exact.stale or (isinstance(signal, ExecutionPin) and not signal.accepts(exact)):
        return replace(plan, reason="no_quote", size_rao=None), [QuoteRequest(target, signal.netuid, block, "tao_to_alpha", size)]
    if not usable_output(exact):
        return replace(plan, reason="invalid_quote", size_rao=None), []
    if exact.price_impact is None or exact.slippage_rao is None:
        return replace(plan, reason="missing_impact", size_rao=None), []
    chosen = exact
    ceiling = Fraction(limits.max_price_impact)
    if exact.price_impact > limits.max_price_impact or int(exact.slippage_rao) > size * ceiling:
        # An impact cap can reduce size only to a smaller independently observed quote.
        candidates = session.scalars(select(LiquidityEstimate).where(
            LiquidityEstimate.lifecycle_id == target, LiquidityEstimate.block_number == block,
            LiquidityEstimate.direction == "tao_to_alpha", LiquidityEstimate.model_version == MODEL_VERSION,
            LiquidityEstimate.stale.is_(False), LiquidityEstimate.size_rao > 0, LiquidityEstimate.size_rao < size,
            LiquidityEstimate.output_rao > 0, LiquidityEstimate.fee_rao.is_not(None),
            LiquidityEstimate.price_impact.between(0, limits.max_price_impact),
            LiquidityEstimate.slippage_rao * ceiling.denominator <= LiquidityEstimate.size_rao * ceiling.numerator,
        ).order_by(LiquidityEstimate.size_rao.desc()))
        # PostgreSQL's NUMERIC NaN compares greater than zero. SQL alone is not validation.
        chosen = next((row for row in candidates if usable_output(row)
                       and (not isinstance(signal, ExecutionPin) or signal.accepts(row))), None)
        if chosen is None:
            return replace(plan, reason="impact_cap", size_rao=None), []
        plan = replace(plan, size_rao=int(chosen.size_rao), binding="impact_cap")
    plan.inputs.update(quote=quote_evidence(chosen), binding=plan.binding, cash_after_rao=current.available_rao - int(chosen.size_rao))
    return plan, []


def peak_equity(
    session: Session, account_id: int, block: int, evaluated_at: datetime, opening_rao: int, equity: int | None,
    method: str = "spot",
) -> int | None:
    # PostgreSQL GREATEST ignores NULL marks, including the absent pre-fill
    # marks on older rows. Only observations already visible to this signal count.
    observed = func.greatest(PaperSnapshot.equity_before_tao_rao, PaperSnapshot.equity_tao_rao)
    peak = session.scalar(
        select(func.max(observed)).where(
            PaperSnapshot.account_id == account_id,
            func.coalesce(PaperSnapshot.valuation_method, "spot") == method,
            PaperSnapshot.block_number <= block,
            PaperSnapshot.as_of <= evaluated_at,
        )
    )
    if peak is not None and whole_rao(peak) is None:
        return None  # A corrupt historic high must not silently loosen the drawdown limit.
    return max(mark for mark in (opening_rao, equity, whole_rao(peak)) if mark is not None)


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
    return {key: price for key, raw in rows if (price := whole_rao(raw)) is not None}
