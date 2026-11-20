"""Order gates. A rejection records a reason and does not post to the ledger."""

from __future__ import annotations

from dataclasses import dataclass

from app.backtesting.accounting.ledger import Ledger
from app.blockchain.parse import FEE_RATE_DENOMINATOR
from app.database.models.base import RAO_PER_TAO


@dataclass(frozen=True)
class RiskPolicy:
    max_order_tao_rao: int | None = None
    max_position_alpha_rao: int | None = None
    max_positions: int | None = None
    max_concentration_bps: int | None = None
    max_drawdown_tao_rao: int | None = None
    max_loss_tao_rao: int | None = None
    max_fee_rao: int | None = None
    enforce_reserve: bool = False


@dataclass(frozen=True)
class RiskOrder:
    side: str
    lifecycle_id: int
    gross_tao_rao: int | None = None
    alpha_out_rao: int | None = None
    gross_alpha_rao: int | None = None
    fee_rate: int | None = None
    tao_reserve_rao: int | None = None
    spot_rao: int | None = None
    equity_tao_rao: int | None = None
    peak_equity_tao_rao: int | None = None


@dataclass(frozen=True)
class RiskDecision:
    allowed: bool
    reason: str | None


def check_order(order: RiskOrder, book: Ledger, policy: RiskPolicy) -> RiskDecision:
    """Read the ledger. This function does not post."""
    if order.side == "sell":
        held = book.alpha_balance(order.lifecycle_id)
        if order.gross_alpha_rao is None or order.gross_alpha_rao > held:
            return RiskDecision(False, "insufficient_alpha")
        return RiskDecision(True, None)
    if order.side != "buy":
        return RiskDecision(False, "unsupported_side")
    gross = order.gross_tao_rao or 0
    if policy.max_order_tao_rao is not None and gross > policy.max_order_tao_rao:
        return RiskDecision(False, "order_size")
    if policy.max_fee_rao is not None:
        if order.fee_rate is None:
            return RiskDecision(False, "missing_fee")
        fee = (gross * order.fee_rate) // FEE_RATE_DENOMINATOR
        if fee > policy.max_fee_rao:
            return RiskDecision(False, "fee_cap")
    if policy.enforce_reserve:
        if order.tao_reserve_rao is None:
            return RiskDecision(False, "missing_liquidity")
        if gross > order.tao_reserve_rao:
            return RiskDecision(False, "insufficient_liquidity")
    held = book.alpha_balance(order.lifecycle_id)
    added = order.alpha_out_rao or 0
    if policy.max_position_alpha_rao is not None and held + added > policy.max_position_alpha_rao:
        return RiskDecision(False, "position_cap")
    open_count = sum(1 for lifecycle_id in book._alpha if book.alpha_balance(lifecycle_id) > 0)
    if policy.max_positions is not None and held == 0 and open_count >= policy.max_positions:
        return RiskDecision(False, "max_positions")
    if policy.max_concentration_bps is not None:
        blocked = _concentration(order, held + added, policy.max_concentration_bps)
        if blocked is not None:
            return blocked
    if policy.max_drawdown_tao_rao is not None:
        if order.peak_equity_tao_rao is None or order.equity_tao_rao is None:
            return RiskDecision(False, "missing_mark")
        if order.peak_equity_tao_rao - order.equity_tao_rao >= policy.max_drawdown_tao_rao:
            return RiskDecision(False, "drawdown_halt")
    if policy.max_loss_tao_rao is not None and -book.realized_tao_rao >= policy.max_loss_tao_rao:
        return RiskDecision(False, "loss_limit")
    return RiskDecision(True, None)


def exit_trigger(
    executable_price_rao: int | None,
    *,
    stop_rao: int | None = None,
    take_rao: int | None = None,
    candle_low_rao: int | None = None,
    candle_high_rao: int | None = None,
) -> str | None:
    """A stop or take uses the executable price. Candle extremes do not fire the rule."""
    del candle_low_rao, candle_high_rao
    if executable_price_rao is None:
        return None
    if stop_rao is not None and executable_price_rao <= stop_rao:
        return "stop"
    if take_rao is not None and executable_price_rao >= take_rao:
        return "take"
    return None


def _concentration(order: RiskOrder, alpha_after: int, max_bps: int) -> RiskDecision | None:
    if order.spot_rao is None or order.equity_tao_rao is None or order.gross_tao_rao is None:
        return RiskDecision(False, "missing_mark")
    position = (alpha_after * order.spot_rao) // RAO_PER_TAO
    equity_after = order.equity_tao_rao - order.gross_tao_rao + ((order.alpha_out_rao or 0) * order.spot_rao) // RAO_PER_TAO
    if equity_after <= 0:
        return RiskDecision(False, "missing_mark")
    if position * 10_000 > equity_after * max_bps:
        return RiskDecision(False, "concentration")
    return None
