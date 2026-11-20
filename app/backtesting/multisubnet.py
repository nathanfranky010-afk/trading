"""One TAO balance across subnets. A block is applied in strategy order, and cash is spent once."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from app.backtesting.accounting.ledger import Ledger


@dataclass(frozen=True)
class MarketWindow:
    lifecycle_id: int
    netuid: int
    open_block: int
    close_block: int | None
    tao_reserve_rao: int | None


@dataclass(frozen=True)
class Spend:
    strategy: str
    lifecycle_id: int
    block: int
    tao_rao: int
    alpha_rao: int | None


@dataclass(frozen=True)
class SpendResult:
    strategy: str
    lifecycle_id: int
    status: str
    reason: str | None
    tao_left_rao: int


def settle(book: Ledger, windows: tuple[MarketWindow, ...], spends: tuple[Spend, ...]) -> tuple[SpendResult, ...]:
    """Apply buys in block order. A rejected spend leaves the ledger unchanged."""
    results: list[SpendResult] = []
    ordered = tuple(sorted(spends, key=lambda spend: (spend.block, spend.strategy, spend.lifecycle_id)))
    for spend in ordered:
        reason = _reject_buy(book, windows, spend)
        if reason is None:
            assert spend.alpha_rao is not None
            book.post_buy(f"{spend.strategy}:{spend.block}", spend.lifecycle_id, spend.tao_rao, spend.alpha_rao)
            results.append(SpendResult(spend.strategy, spend.lifecycle_id, "observed", None, book.tao_balance()))
        else:
            results.append(SpendResult(spend.strategy, spend.lifecycle_id, "rejected", reason, book.tao_balance()))
    return tuple(results)


def rotate(
    book: Ledger,
    windows: tuple[MarketWindow, ...],
    *,
    source_lifecycle_id: int,
    dest_lifecycle_id: int,
    block: int,
    gross_alpha_rao: int,
    observed_tao_out_rao: int | None,
    observed_dest_alpha_rao: int | None,
) -> str:
    """Sell the source for observed TAO, then buy the destination. Alpha does not move directly."""
    if _window(windows, source_lifecycle_id, block) is None or _window(windows, dest_lifecycle_id, block) is None:
        return "lifecycle_closed"
    if observed_tao_out_rao is None:
        return "no_observed_output"
    if gross_alpha_rao > book.alpha_balance(source_lifecycle_id):
        return "insufficient_alpha"
    book.post_sell(f"rotate-sell:{block}", source_lifecycle_id, gross_alpha_rao, observed_tao_out_rao)
    if observed_dest_alpha_rao is None:
        return "tao_cash"
    dest = _window(windows, dest_lifecycle_id, block)
    assert dest is not None
    if dest.tao_reserve_rao is None:
        return "missing_liquidity"
    if observed_tao_out_rao > dest.tao_reserve_rao or observed_tao_out_rao > book.tao_balance():
        return "insufficient_liquidity"
    book.post_buy(f"rotate-buy:{block}", dest_lifecycle_id, observed_tao_out_rao, observed_dest_alpha_rao)
    return "rotated"


def paired_correlation(left: tuple[Decimal, ...], right: tuple[Decimal, ...]) -> Decimal | None:
    """Pearson correlation of two aligned return samples. A constant sample stays empty."""
    if len(left) != len(right) or len(left) < 2:
        return None
    count = Decimal(len(left))
    mean_left = sum(left, Decimal(0)) / count
    mean_right = sum(right, Decimal(0)) / count
    var_left = sum((value - mean_left) ** 2 for value in left)
    var_right = sum((value - mean_right) ** 2 for value in right)
    if var_left == 0 or var_right == 0:
        return None
    covariance = sum((a - mean_left) * (b - mean_right) for a, b in zip(left, right))
    return covariance / (var_left.sqrt() * var_right.sqrt())


def concentration_bps(notionals_tao_rao: dict[int, int | None]) -> int | None:
    if not notionals_tao_rao or any(value is None for value in notionals_tao_rao.values()):
        return None
    amounts = [value for value in notionals_tao_rao.values() if value is not None]
    total = sum(amounts)
    if total <= 0:
        return None
    return max(amounts) * 10_000 // total


def _reject_buy(book: Ledger, windows: tuple[MarketWindow, ...], spend: Spend) -> str | None:
    window = _window(windows, spend.lifecycle_id, spend.block)
    if window is None:
        known = any(item.lifecycle_id == spend.lifecycle_id for item in windows)
        return "lifecycle_closed" if known else "unknown_lifecycle"
    if sum(1 for item in windows if item.netuid == window.netuid and _open(item, spend.block)) > 1:
        return "netuid_overlap"
    if spend.tao_rao <= 0 or spend.alpha_rao is None or spend.alpha_rao <= 0:
        return "no_observed_output"
    if window.tao_reserve_rao is None:
        return "missing_liquidity"
    if spend.tao_rao > window.tao_reserve_rao:
        return "insufficient_liquidity"
    if spend.tao_rao > book.tao_balance():
        return "insufficient_tao"
    return None


def _window(windows: tuple[MarketWindow, ...], lifecycle_id: int, block: int) -> MarketWindow | None:
    for window in windows:
        if window.lifecycle_id == lifecycle_id and _open(window, block):
            return window
    return None


def _open(window: MarketWindow, block: int) -> bool:
    if block < window.open_block:
        return False
    if window.close_block is not None and block > window.close_block:
        return False
    return True
