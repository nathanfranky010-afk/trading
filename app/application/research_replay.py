"""Paper replay for one frozen shortlist. No signing, no live orders, no network.

Costs come from stored runtime quotes. A modeled impact is not charged twice:
the quote output already includes it, and the fee inside the quote is recorded
and not added again. `execution_enabled` on every result is false.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_DOWN

from app.application.fixture_book import FixtureBook
from app.application.research_snapshot import QuoteView, _impact
from app.backtesting.execution.runtime_quote import QuoteRequest, StoredQuote, settle_quote
from app.risk.decision import POLICY_VERSION, Policy, RiskRequest, evaluate

RESULT_KIND = "simulated_observation"
STRATEGY_NOTE = (
    "The frozen entry is the research shortlist. The horizon is momentum version 0 "
    "(return_bars 24). MomentumStrategy.evaluate is not re-run, and no live signal is approved."
)


@dataclass
class Position:
    lifecycle_id: int
    alpha_rao: int
    entry_block: int
    entry_spot_rao: int
    entry_price_rao: int
    cost_rao: int


@dataclass
class ReplayState:
    run_id: str
    cash_rao: int
    peak_equity_rao: int
    positions: dict[int, Position] = field(default_factory=dict)
    killed: bool = False
    kill_reason: str | None = None
    kill_cleared_at: str | None = None
    consecutive_losses: int = 0
    ledger: list[dict] = field(default_factory=list)
    decisions: list[dict] = field(default_factory=list)
    posted: list[str] = field(default_factory=list)
    execution_enabled: bool = False

    def to_dict(self) -> dict:
        return json.loads(json.dumps(self, default=_encode))

    @classmethod
    def from_dict(cls, payload: dict) -> ReplayState:
        state = cls(
            run_id=str(payload["run_id"]),
            cash_rao=int(payload["cash_rao"]),
            peak_equity_rao=int(payload["peak_equity_rao"]),
            killed=bool(payload["killed"]),
            kill_reason=payload.get("kill_reason"),
            kill_cleared_at=payload.get("kill_cleared_at"),
            consecutive_losses=int(payload.get("consecutive_losses") or 0),
            ledger=list(payload.get("ledger") or []),
            decisions=list(payload.get("decisions") or []),
            posted=list(payload.get("posted") or []),
            execution_enabled=False,
        )
        for raw in payload.get("positions") or []:
            position = Position(
                int(raw["lifecycle_id"]),
                int(raw["alpha_rao"]),
                int(raw["entry_block"]),
                int(raw["entry_spot_rao"]),
                int(raw["entry_price_rao"]),
                int(raw["cost_rao"]),
            )
            state.positions[position.lifecycle_id] = position
        return state


def manifest_checksum(manifest: dict) -> str:
    body = {key: value for key, value in manifest.items() if key != "checksum"}
    text = json.dumps(body, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def clear_kill(state: ReplayState, *, at: str, actor: str) -> None:
    """Only an explicit owner action clears a kill. The time is UTC."""
    state.killed = False
    state.kill_reason = None
    state.kill_cleared_at = at
    state.consecutive_losses = 0
    _post(
        state,
        {
            "kind": "owner_reset",
            "actor": actor,
            "at": at,
            "cash_delta_rao": 0,
            "fee_rao": 0,
            "execution_enabled": False,
        },
        f"{state.run_id}:owner_reset:{at}",
    )


def replay(
    book: FixtureBook,
    manifest: dict,
    state: ReplayState | None = None,
    *,
    stop_after: int | None = None,
) -> dict:
    """Replay the manifest. A repeated key does not post a second ledger row."""
    missing = _missing_limits(manifest)
    checksum = manifest_checksum(manifest)
    if missing:
        report = _report(manifest, state or _fresh(manifest), "limits_unset", checksum, refusal=missing)
        return report
    current = state or _fresh(manifest)
    current.execution_enabled = False
    def _order_key(row: dict) -> tuple:
        action = str(row.get("action") or "BUY")
        # Exits free a slot before a new buy at the same block is considered.
        phase = 0 if action in {"SELL", "REDUCE"} else 1
        return (int(row["decision_block"]), phase, int(row["lifecycle_id"]))

    orders = sorted(manifest.get("orders") or [], key=_order_key)
    for order in orders:
        _exits_before(book, manifest, current, int(order["decision_block"]))
        _entry_or_exit(book, manifest, current, order)
        if stop_after is not None and len(current.ledger) >= stop_after:
            return _report(manifest, current, "interrupted", checksum)
    if orders:
        last = max(int(row["decision_block"]) for row in orders)
        _exits_before(book, manifest, current, last + int(manifest["horizon_blocks"]) + int(manifest["fill_delay_blocks"]) + 1)
    else:
        _exits_before(book, manifest, current, int(manifest.get("through_block") or 0))
    return _report(manifest, current, "completed", checksum)


def _fresh(manifest: dict) -> ReplayState:
    cash = int(manifest["starting_tao_rao"])
    return ReplayState(str(manifest["run_id"]), cash, cash)


def _missing_limits(manifest: dict) -> str | None:
    required = (
        "run_id",
        "starting_tao_rao",
        "fill_delay_blocks",
        "max_pool_share",
        "max_round_trip_impact",
        "max_exit_impact",
        "max_adverse_move",
        "max_open_positions",
        "max_subnet_share",
        "max_total_exposure",
        "min_cash_rao",
        "kill_drawdown_rao",
        "kill_flatten",
        "kill_consecutive_losses",
        "chain_reserve_multiple",
        "min_stake_rao",
        "risk_budget",
        "stop_distance",
        "horizon_blocks",
        "strategy_name",
        "strategy_version",
        "policy_version",
        "fee_rate_setting",
    )
    for name in required:
        if name not in manifest:
            return name
        if manifest[name] is None and name != "fee_rate_setting":
            return name
    return None


def _entry_or_exit(book: FixtureBook, manifest: dict, state: ReplayState, order: dict) -> None:
    action = str(order.get("action") or "BUY")
    lifecycle_id = int(order["lifecycle_id"])
    decision = int(order["decision_block"])
    delay = int(manifest["fill_delay_blocks"])
    fill_block = decision + delay
    signal_id = str(order.get("signal_id") or f"{lifecycle_id}:{decision}:{action}")
    if action == "BUY" and state.killed:
        _decide(state, signal_id, lifecycle_id, decision, fill_block, "kill_halt")
        return
    if action in {"SELL", "REDUCE"}:
        _close(book, manifest, state, lifecycle_id, fill_block, signal_id, "exit")
        return
    if action != "BUY":
        _decide(state, signal_id, lifecycle_id, decision, fill_block, "unsupported_action")
        return
    reason = _buy(book, manifest, state, lifecycle_id, decision, fill_block, signal_id, order)
    _decide(state, signal_id, lifecycle_id, decision, fill_block, reason or "filled")


def _buy(
    book: FixtureBook,
    manifest: dict,
    state: ReplayState,
    lifecycle_id: int,
    decision: int,
    fill_block: int,
    signal_id: str,
    order: dict,
) -> str | None:
    if f"{state.run_id}:{signal_id}:fill" in state.posted:
        return None
    quotes = book.quotes(fill_block, lifecycle_id)
    buys = [quote for quote in quotes if quote.direction == "tao_to_alpha"]
    if not buys:
        return "no_quote_at_fill"
    spot_decision = _spot(book, decision, lifecycle_id)
    spot_fill = _spot(book, fill_block, lifecycle_id)
    moved = _adverse(spot_decision, spot_fill, Decimal(str(manifest["max_adverse_move"])))
    if moved:
        return "price_moved"
    reserve = _reserve(book, fill_block, lifecycle_id)
    if reserve is None:
        reserve = _reserve(book, decision, lifecycle_id)
    requested = int(order["size_rao"]) if order.get("size_rao") is not None else None
    if reserve is not None and requested is not None and requested > reserve * int(manifest["chain_reserve_multiple"]):
        return "reserve_multiple"
    budget = _budget(state.cash_rao, Decimal(str(manifest["risk_budget"])), Decimal(str(manifest["stop_distance"])))
    if budget is None or budget <= 0:
        return "risk_budget_not_configured"
    pool_cap = None if reserve is None else int((Decimal(reserve) * Decimal(str(manifest["max_pool_share"]))).to_integral_value(ROUND_DOWN))
    ceiling = budget if pool_cap is None else min(budget, pool_cap)
    if requested is not None:
        ceiling = min(ceiling, requested)
    chosen = _largest_buy(buys, ceiling, Decimal(str(manifest["max_round_trip_impact"])))
    if chosen is None:
        if pool_cap is not None and all(quote.size_rao > pool_cap for quote in buys):
            return "depth_cap"
        if any(quote.slippage_rao is None for quote in buys if quote.size_rao <= ceiling):
            return "missing_impact"
        return "impact_cap"
    if chosen.slippage_rao is None:
        return "missing_impact"
    exit_quote = _exit_quote(quotes, int(chosen.output_rao or 0))
    if exit_quote is None:
        exit_reason = "missing_exit_quote"
    elif exit_quote.slippage_rao is None:
        return "missing_impact"
    else:
        exit_impact = _impact(exit_quote.slippage_rao, exit_quote.size_rao)
        exit_reason = None
        if exit_impact is None:
            return "missing_impact"
        if exit_impact > Decimal(str(manifest["max_exit_impact"])):
            exit_reason = "exit_impact_cap"
    if exit_reason is not None:
        return exit_reason
    fee = int(chosen.fee_rao or 0)
    if chosen.size_rao < int(manifest["min_stake_rao"]) + fee:
        return "below_min_stake"
    round_trip = _impact(chosen.slippage_rao, chosen.size_rao)
    assert exit_quote is not None and round_trip is not None
    sell_impact = _impact(exit_quote.slippage_rao, exit_quote.size_rao)
    assert sell_impact is not None
    mark = _equity(book, state, fill_block)
    if mark is None:
        return "missing_mark"
    equity, _liquid = mark
    decision_result = evaluate(
        _policy(manifest),
        _request(
            manifest,
            state,
            signal_id,
            lifecycle_id,
            fill_block,
            chosen,
            round_trip + sell_impact,
            sell_impact,
            equity,
            pool_cap,
            reserve,
        ),
    )
    if decision_result.verdict == "REJECT":
        return decision_result.reason
    size = int(decision_result.permitted_rao or chosen.size_rao)
    if size != chosen.size_rao:
        return decision_result.reason or "quote_mismatch"
    filled = settle_quote(
        QuoteRequest(lifecycle_id, _netuid(book, lifecycle_id), fill_block, "tao_to_alpha", size),
        _stored(chosen, fill_block),
        market_kind="alpha_amm",
        spec_version=492,
        fee_rate=None,
        spot_rao=spot_fill,
    )
    if filled.status != "filled" or filled.alpha_rao is None:
        return filled.reason or "no_quote_at_fill"
    state.cash_rao -= size
    state.positions[lifecycle_id] = Position(
        lifecycle_id,
        int(filled.alpha_rao),
        fill_block,
        int(spot_fill or spot_decision or 0),
        int(filled.price_rao or 0),
        size,
    )
    _post(
        state,
        {
            "kind": "fill",
            "signal_id": signal_id,
            "lifecycle_id": lifecycle_id,
            "block": fill_block,
            "decision_block": decision,
            "cash_delta_rao": -size,
            "alpha_rao": int(filled.alpha_rao),
            "fee_rao": int(filled.fee_rao or 0),
            "fee_asset": filled.fee_asset,
            "impact": format(round_trip, "f"),
            "quote_block": fill_block,
            "execution_enabled": False,
        },
        f"{state.run_id}:{signal_id}:fill",
    )
    _mark_to_market(book, manifest, state, fill_block)
    return None


def _close(
    book: FixtureBook,
    manifest: dict,
    state: ReplayState,
    lifecycle_id: int,
    fill_block: int,
    signal_id: str,
    kind: str,
) -> str | None:
    position = state.positions.get(lifecycle_id)
    if f"{state.run_id}:{lifecycle_id}:{kind}:{fill_block}" in state.posted:
        return None
    if position is None:
        _decide(state, signal_id, lifecycle_id, fill_block, fill_block, "no_position")
        return "no_position"
    end = _ended(book, lifecycle_id)
    if end is not None and end <= fill_block:
        return _deregister(book, state, position, end, signal_id)
    quote = _exact(book.quotes(fill_block, lifecycle_id), "alpha_to_tao", position.alpha_rao)
    if quote is None:
        _decide(state, signal_id, lifecycle_id, fill_block, fill_block, "no_quote_at_fill")
        return "no_quote_at_fill"
    filled = settle_quote(
        QuoteRequest(lifecycle_id, _netuid(book, lifecycle_id), fill_block, "alpha_to_tao", position.alpha_rao),
        _stored(quote, fill_block),
        market_kind="alpha_amm",
        spec_version=492,
        fee_rate=None,
        spot_rao=_spot(book, fill_block, lifecycle_id),
    )
    if filled.status != "filled" or filled.tao_rao is None:
        _decide(state, signal_id, lifecycle_id, fill_block, fill_block, filled.reason or "no_quote_at_fill")
        return filled.reason
    state.cash_rao += int(filled.tao_rao)
    pnl = int(filled.tao_rao) - position.cost_rao
    state.consecutive_losses = state.consecutive_losses + 1 if pnl < 0 else 0
    stop_gap = None
    if kind == "stop":
        stop_level = int((Decimal(position.entry_spot_rao) * (Decimal(1) - Decimal(str(manifest["stop_distance"])))).to_integral_value(ROUND_DOWN))
        fill_price = int(filled.price_rao or 0)
        stop_gap = stop_level - fill_price
    _post(
        state,
        {
            "kind": kind,
            "signal_id": signal_id,
            "lifecycle_id": lifecycle_id,
            "block": fill_block,
            "cash_delta_rao": int(filled.tao_rao),
            "fee_rao": int(filled.fee_rao or 0),
            "fee_asset": filled.fee_asset,
            "price_pnl_rao": pnl,
            "stop_slippage_rao": stop_gap,
            "quote_block": fill_block,
            "execution_enabled": False,
        },
        f"{state.run_id}:{lifecycle_id}:{kind}:{fill_block}",
    )
    del state.positions[lifecycle_id]
    _mark_to_market(book, manifest, state, fill_block)
    return None


def _deregister(book: FixtureBook, state: ReplayState, position: Position, end_block: int, signal_id: str) -> str:
    payout = _payout(book, position)
    state.cash_rao += payout
    pnl = payout - position.cost_rao
    _post(
        state,
        {
            "kind": "DEREGISTRATION_SETTLEMENT",
            "signal_id": signal_id,
            "lifecycle_id": position.lifecycle_id,
            "block": end_block,
            "cash_delta_rao": payout,
            "fee_rao": 0,
            "fee_asset": None,
            "price_impact_rao": 0,
            "price_pnl_rao": pnl,
            "estimated": False,
            "execution_enabled": False,
        },
        f"{state.run_id}:{position.lifecycle_id}:DEREGISTRATION_SETTLEMENT",
    )
    state.positions.pop(position.lifecycle_id, None)
    return "deregistered"


def _exits_before(book: FixtureBook, manifest: dict, state: ReplayState, before_block: int) -> None:
    for lifecycle_id in list(state.positions):
        position = state.positions.get(lifecycle_id)
        if position is None:
            continue
        end = _ended(book, lifecycle_id)
        if end is not None and position.entry_block < end < before_block:
            _deregister(book, state, position, end, f"end:{lifecycle_id}")
            continue
        position = state.positions.get(lifecycle_id)
        if position is None:
            continue
        stop_block = _stop_block(book, manifest, position, before_block)
        if stop_block is not None:
            fill = stop_block + int(manifest["fill_delay_blocks"])
            if fill < before_block:
                _close(book, manifest, state, lifecycle_id, fill, f"stop:{lifecycle_id}", "stop")
                continue
        horizon_fill = position.entry_block + int(manifest["horizon_blocks"]) + int(manifest["fill_delay_blocks"])
        if horizon_fill < before_block and lifecycle_id in state.positions:
            _close(book, manifest, state, lifecycle_id, horizon_fill, f"horizon:{lifecycle_id}", "exit")


def _stop_block(book: FixtureBook, manifest: dict, position: Position, before_block: int) -> int | None:
    if position.entry_spot_rao <= 0:
        return None
    stop = Decimal(position.entry_spot_rao) * (Decimal(1) - Decimal(str(manifest["stop_distance"])))
    for bar in book.data.get("spot_bars") or []:
        if int(bar["lifecycle_id"]) != position.lifecycle_id:
            continue
        block = int(bar["block_number"])
        if block <= position.entry_block or block >= before_block:
            continue
        if Decimal(int(bar["close_rao"])) < stop:
            return block
    return None


def _mark_to_market(book: FixtureBook, manifest: dict, state: ReplayState, block: int) -> None:
    marked = _equity(book, state, block)
    if marked is None:
        return
    equity, _liquid = marked
    if equity > state.peak_equity_rao:
        state.peak_equity_rao = equity
    drawdown = state.peak_equity_rao - equity
    if not state.killed and drawdown >= int(manifest["kill_drawdown_rao"]):
        state.killed = True
        state.kill_reason = "drawdown"
    if not state.killed and state.consecutive_losses >= int(manifest["kill_consecutive_losses"]):
        state.killed = True
        state.kill_reason = "consecutive_losses"
    if state.killed and manifest["kill_flatten"]:
        for lifecycle_id in list(state.positions):
            _close(book, manifest, state, lifecycle_id, block, f"flatten:{lifecycle_id}:{block}", "flatten")


def _equity(book: FixtureBook, state: ReplayState, block: int) -> tuple[int, int] | None:
    liquid = 0
    for position in state.positions.values():
        quote = _exact(book.quotes(block, position.lifecycle_id), "alpha_to_tao", position.alpha_rao)
        if quote is None or quote.output_rao is None:
            return None
        liquid += int(quote.output_rao)
    return state.cash_rao + liquid, liquid


def _policy(manifest: dict) -> Policy:
    return Policy(
        version=str(manifest["policy_version"]),
        require_expiry=True,
        require_quote=True,
        require_regime=False,
        require_correlation=False,
        require_volatility=False,
        require_drawdown=True,
        enforce_reserve=True,
        risk_budget=Decimal(str(manifest["risk_budget"])),
        stop_distance=Decimal(str(manifest["stop_distance"])),
        max_drawdown_rao=int(manifest["kill_drawdown_rao"]),
        max_open_positions=int(manifest["max_open_positions"]),
        max_subnet_share=Decimal(str(manifest["max_subnet_share"])),
        max_total_exposure=Decimal(str(manifest["max_total_exposure"])),
        min_cash_rao=int(manifest["min_cash_rao"]),
        max_pool_share=Decimal(str(manifest["max_pool_share"])),
        max_round_trip_impact=Decimal(str(manifest["max_round_trip_impact"])),
        max_exit_impact=Decimal(str(manifest["max_exit_impact"])),
        allow_scale_in=bool(manifest.get("allow_scale_in") or False),
    )


def _request(
    manifest: dict,
    state: ReplayState,
    signal_id: str,
    lifecycle_id: int,
    fill_block: int,
    quote: QuoteView,
    round_trip: Decimal,
    exit_impact: Decimal,
    equity: int,
    pool_cap: int | None,
    reserve: int | None,
) -> RiskRequest:
    size = quote.size_rao
    share = Decimal(size) / Decimal(equity) if equity else Decimal(0)
    liquid_open = equity - state.cash_rao
    total = Decimal(liquid_open + size) / Decimal(equity) if equity else Decimal(0)
    pool_share = None if reserve in (None, 0) else Decimal(size) / Decimal(reserve)
    when = datetime(2026, 6, 1, tzinfo=timezone.utc) + timedelta(seconds=fill_block)
    return RiskRequest(
        signal_id=signal_id,
        signal_block=fill_block,
        expires_at=when + timedelta(hours=1),
        evaluated_at=when,
        strategy=str(manifest["strategy_name"]),
        strategy_version=str(manifest["strategy_version"]),
        lifecycle_id=lifecycle_id,
        netuid=lifecycle_id,
        block_number=fill_block,
        spec_version=492,
        action="BUY",
        requested_rao=size,
        equity_rao=equity,
        cash_rao=state.cash_rao,
        held_alpha_rao=0,
        spot_rao=1,
        reserve_tao_rao=reserve,
        quote_size_rao=size,
        quote_output_rao=int(quote.output_rao or 0),
        quote_slippage_rao=int(quote.slippage_rao or 0),
        spot_block=fill_block,
        peak_equity_rao=state.peak_equity_rao,
        execution_enabled=False,
        open_positions=len(state.positions),
        lifecycle_already_open=lifecycle_id in state.positions,
        subnet_share=share,
        total_exposure_share=total,
        pool_share=pool_share,
        round_trip_impact=round_trip,
        exit_impact=exit_impact,
        exit_quote_missing=False,
        reserve_multiple_breach=False,
        cash_after_rao=state.cash_rao - size,
    )


def _largest_buy(quotes: list[QuoteView], ceiling: int, max_impact: Decimal) -> QuoteView | None:
    fitting = [quote for quote in quotes if quote.size_rao <= ceiling and quote.output_rao]
    fitting.sort(key=lambda quote: quote.size_rao, reverse=True)
    for quote in fitting:
        impact = _impact(quote.slippage_rao, quote.size_rao)
        if impact is None:
            if quote.size_rao == fitting[0].size_rao:
                return quote
            continue
        if impact <= max_impact:
            return quote
    return None


def _exit_quote(quotes: tuple[QuoteView, ...], alpha_rao: int) -> QuoteView | None:
    return _exact(quotes, "alpha_to_tao", alpha_rao)


def _exact(quotes: tuple[QuoteView, ...], direction: str, size_rao: int) -> QuoteView | None:
    for quote in quotes:
        if quote.direction == direction and quote.size_rao == size_rao:
            return quote
    return None


def _stored(quote: QuoteView, block: int) -> StoredQuote:
    return StoredQuote(
        quote.lifecycle_id,
        block,
        quote.direction,
        quote.size_rao,
        quote.output_rao,
        quote.fee_rao,
    )


def _spot(book: FixtureBook, block: int, lifecycle_id: int) -> int | None:
    for row in book.observations(block, (lifecycle_id,)):
        if row.lifecycle_id == lifecycle_id and row.spot_rao is not None:
            return int(row.spot_rao)
    return None


def _reserve(book: FixtureBook, block: int, lifecycle_id: int) -> int | None:
    for row in book.observations(block, (lifecycle_id,)):
        if row.lifecycle_id == lifecycle_id and row.reserve_rao is not None:
            return int(row.reserve_rao)
    return None


def _adverse(before: int | None, after: int | None, limit: Decimal) -> bool:
    if before is None or after is None or before <= 0:
        return False
    move = (Decimal(after) - Decimal(before)) / Decimal(before)
    return move > limit


def _budget(equity: int, risk: Decimal, distance: Decimal) -> int | None:
    if equity <= 0 or risk <= 0 or distance <= 0:
        return None
    return int((Decimal(equity) * risk / distance).to_integral_value(ROUND_DOWN))


def _ended(book: FixtureBook, lifecycle_id: int) -> int | None:
    for row in book.data["lifecycles"]:
        if int(row["lifecycle_id"]) == lifecycle_id and row.get("ended_block") is not None:
            return int(row["ended_block"])
    return None


def _payout(book: FixtureBook, position: Position) -> int:
    raw = book.data.get("dissolution") or {}
    if int(raw.get("lifecycle_id") or 0) != position.lifecycle_id:
        return 0
    holder = int(raw["holder_alpha_rao"])
    total = holder + int(raw["other_alpha_rao"]) + int(raw["protocol_alpha_rao"])
    if total <= 0:
        return 0
    # Scale the known pool payout by the alpha this position actually holds.
    full = int(raw["pool_tao_rao"]) * holder // total
    if holder == 0:
        return 0
    return full * position.alpha_rao // holder


def _netuid(book: FixtureBook, lifecycle_id: int) -> int:
    for row in book.data["lifecycles"]:
        if int(row["lifecycle_id"]) == lifecycle_id:
            return int(row["netuid"])
    return lifecycle_id


def _decide(state: ReplayState, signal_id: str, lifecycle_id: int, decision: int, fill: int, reason: str) -> None:
    state.decisions.append(
        {
            "signal_id": signal_id,
            "lifecycle_id": lifecycle_id,
            "decision_block": decision,
            "fill_block": fill,
            "reason": reason,
            "execution_enabled": False,
        }
    )


def _post(state: ReplayState, row: dict, key: str) -> None:
    if key in state.posted:
        return
    row = dict(row)
    row["idempotency_key"] = key
    row["execution_enabled"] = False
    state.ledger.append(row)
    state.posted.append(key)


def _report(manifest: dict, state: ReplayState, status: str, checksum: str, refusal: str | None = None) -> dict:
    price = state.cash_rao - int(manifest.get("starting_tao_rao") or state.cash_rao)
    for position in state.positions.values():
        price -= 0
    return {
        "checksum": checksum,
        "decisions": state.decisions,
        "ending_cash_rao": state.cash_rao,
        "execution_enabled": False,
        "headline": "price_pnl_after_costs",
        "headline_excludes_yield": True,
        "kill_cleared_at": state.kill_cleared_at,
        "kill_reason": state.kill_reason,
        "killed": state.killed,
        "ledger": state.ledger,
        "network_fee": "not_modeled",
        "open_positions": len(state.positions),
        "policy_version": manifest.get("policy_version") or POLICY_VERSION,
        "price_pnl_rao": price,
        "refusal": refusal,
        "result_kind": RESULT_KIND,
        "run_id": state.run_id,
        "status": status,
        "strategy_note": STRATEGY_NOTE,
        "yield_mode": "not_modeled",
        "yield_pnl_rao": 0,
        "state": state.to_dict(),
    }


def _encode(value: object) -> object:
    if isinstance(value, ReplayState):
        return {
            "cash_rao": value.cash_rao,
            "consecutive_losses": value.consecutive_losses,
            "decisions": value.decisions,
            "execution_enabled": False,
            "kill_cleared_at": value.kill_cleared_at,
            "kill_reason": value.kill_reason,
            "killed": value.killed,
            "ledger": value.ledger,
            "peak_equity_rao": value.peak_equity_rao,
            "positions": [
                {
                    "alpha_rao": position.alpha_rao,
                    "cost_rao": position.cost_rao,
                    "entry_block": position.entry_block,
                    "entry_price_rao": position.entry_price_rao,
                    "entry_spot_rao": position.entry_spot_rao,
                    "lifecycle_id": position.lifecycle_id,
                }
                for position in value.positions.values()
            ],
            "posted": value.posted,
            "run_id": value.run_id,
        }
    if isinstance(value, Decimal):
        return format(value, "f")
    raise TypeError(type(value))

