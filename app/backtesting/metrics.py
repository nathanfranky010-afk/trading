"""Performance from a supplied equity path. A missing input stays empty."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal


@dataclass(frozen=True)
class EquityPoint:
    block: int
    equity_tao_rao: int | None
    tao_usd: Decimal | None = None


@dataclass(frozen=True)
class ClosedTrade:
    lifecycle_id: int
    pnl_tao_rao: int
    fee_tao_rao: int | None = None
    hold_blocks: int | None = None
    impact: Decimal | None = None


@dataclass(frozen=True)
class Performance:
    net_pnl_tao_rao: int | None
    gross_pnl_tao_rao: int | None
    total_return: Decimal | None
    usd_return: Decimal | None
    annualized_return: Decimal | None
    max_drawdown_tao_rao: int | None
    drawdown_blocks: int | None
    recovery_blocks: int | None
    volatility: Decimal | None
    sharpe: Decimal | None
    sortino: Decimal | None
    calmar: Decimal | None
    win_rate: Decimal | None
    profit_factor: Decimal | None
    average_win_tao_rao: Decimal | None
    average_loss_tao_rao: Decimal | None
    expectancy_tao_rao: Decimal | None
    turnover: Decimal | None
    exposure: Decimal | None
    holding_blocks: Decimal | None
    fees_tao_rao: int | None
    mean_impact: Decimal | None
    rejected_orders: int
    capacity: None = None
    tail_loss_tao_rao: int | None = None
    attribution_tao_rao: dict[int, int] = field(default_factory=dict)
    concentration_bps: int | None = None
    cash_excess_return: Decimal | None = None
    benchmark_excess_return: Decimal | None = None


def measure(
    points: tuple[EquityPoint, ...],
    trades: tuple[ClosedTrade, ...] = (),
    *,
    deposits_tao_rao: int = 0,
    withdrawals_tao_rao: int = 0,
    rejected_orders: int = 0,
    traded_tao_rao: int | None = None,
    exposed_blocks: int | None = None,
    risk_free_per_period: Decimal | None = None,
    blocks_per_year: int | None = None,
    notionals_tao_rao: dict[int, int | None] | None = None,
    benchmark: tuple[EquityPoint, ...] | None = None,
) -> Performance:
    """Simple returns use the previous equity. The risk-free rate is never assumed to be zero."""
    start, end = _ends(points)
    net = None if start is None or end is None else end - start - deposits_tao_rao + withdrawals_tao_rao
    fees = _fees(trades)
    gross = None if net is None or fees is None else net + fees
    flowed = deposits_tao_rao != 0 or withdrawals_tao_rao != 0
    total = None if flowed or start is None or end is None else _ratio(end - start, start)
    usd = _usd(points)
    span = points[-1].block - points[0].block if len(points) >= 2 else None
    annualized = _annualized(total, span, blocks_per_year)
    drawdown, draw_blocks, recovery, peak = _drawdown(points)
    returns = _returns(points)
    volatility = _volatility(returns)
    sharpe = _ratio_of_mean(returns, volatility, risk_free_per_period)
    sortino = _sortino(returns, risk_free_per_period)
    calmar = _calmar(annualized, drawdown, peak)
    wins = [trade.pnl_tao_rao for trade in trades if trade.pnl_tao_rao > 0]
    losses = [trade.pnl_tao_rao for trade in trades if trade.pnl_tao_rao < 0]
    count = len(trades)
    return Performance(
        net_pnl_tao_rao=net,
        gross_pnl_tao_rao=gross,
        total_return=total,
        usd_return=usd,
        annualized_return=annualized,
        max_drawdown_tao_rao=drawdown,
        drawdown_blocks=draw_blocks,
        recovery_blocks=recovery,
        volatility=volatility,
        sharpe=sharpe,
        sortino=sortino,
        calmar=calmar,
        win_rate=None if count == 0 else Decimal(len(wins)) / Decimal(count),
        profit_factor=None if count == 0 or not losses else Decimal(sum(wins)) / Decimal(-sum(losses)),
        average_win_tao_rao=None if not wins else Decimal(sum(wins)) / Decimal(len(wins)),
        average_loss_tao_rao=None if not losses else Decimal(sum(losses)) / Decimal(len(losses)),
        expectancy_tao_rao=None if count == 0 else Decimal(sum(trade.pnl_tao_rao for trade in trades)) / Decimal(count),
        turnover=_turnover(traded_tao_rao, points),
        exposure=_exposure(exposed_blocks, span),
        holding_blocks=_holding(trades),
        fees_tao_rao=fees,
        mean_impact=_mean_impact(trades),
        rejected_orders=rejected_orders,
        tail_loss_tao_rao=None if count == 0 else min(trade.pnl_tao_rao for trade in trades),
        attribution_tao_rao=_attribution(trades),
        concentration_bps=_concentration(notionals_tao_rao),
        cash_excess_return=total,
        benchmark_excess_return=_excess(total, benchmark),
    )


def _ends(points: tuple[EquityPoint, ...]) -> tuple[int | None, int | None]:
    if not points:
        return None, None
    return points[0].equity_tao_rao, points[-1].equity_tao_rao


def _ratio(change: int, base: int | None) -> Decimal | None:
    if base is None or base <= 0:
        return None
    return Decimal(change) / Decimal(base)


def _fees(trades: tuple[ClosedTrade, ...]) -> int | None:
    if not trades or any(trade.fee_tao_rao is None for trade in trades):
        return None
    return sum(trade.fee_tao_rao or 0 for trade in trades)


def _usd(points: tuple[EquityPoint, ...]) -> Decimal | None:
    if len(points) < 2:
        return None
    start, end = points[0], points[-1]
    if start.equity_tao_rao is None or end.equity_tao_rao is None or start.tao_usd is None or end.tao_usd is None:
        return None
    base = Decimal(start.equity_tao_rao) * start.tao_usd
    if base <= 0:
        return None
    return ((Decimal(end.equity_tao_rao) * end.tao_usd) - base) / base


def _annualized(total: Decimal | None, span: int | None, blocks_per_year: int | None) -> Decimal | None:
    if total is None or span is None or blocks_per_year is None or span < blocks_per_year or total <= -1:
        return None
    return (1 + total) ** (Decimal(blocks_per_year) / Decimal(span)) - 1


def _drawdown(points: tuple[EquityPoint, ...]) -> tuple[int | None, int | None, int | None, int | None]:
    if not points or any(point.equity_tao_rao is None for point in points):
        return None, None, None, None
    peak = points[0].equity_tao_rao or 0
    peak_block = points[0].block
    worst = 0
    worst_peak = peak
    worst_peak_block = peak_block
    trough_block = peak_block
    for point in points:
        equity = point.equity_tao_rao or 0
        if equity >= peak:
            peak = equity
            peak_block = point.block
            continue
        drop = peak - equity
        if drop > worst:
            worst = drop
            worst_peak = peak
            worst_peak_block = peak_block
            trough_block = point.block
    if worst == 0:
        return 0, 0, 0, peak
    recovery = None
    for point in points:
        if point.block <= trough_block:
            continue
        if (point.equity_tao_rao or 0) >= worst_peak:
            recovery = point.block - trough_block
            break
    return worst, trough_block - worst_peak_block, recovery, worst_peak


def _returns(points: tuple[EquityPoint, ...]) -> tuple[Decimal, ...] | None:
    if len(points) < 2:
        return None
    values: list[Decimal] = []
    for previous, current in zip(points, points[1:]):
        if previous.equity_tao_rao is None or previous.equity_tao_rao <= 0 or current.equity_tao_rao is None:
            return None
        values.append(Decimal(current.equity_tao_rao - previous.equity_tao_rao) / Decimal(previous.equity_tao_rao))
    return tuple(values)


def _volatility(returns: tuple[Decimal, ...] | None) -> Decimal | None:
    if returns is None or len(returns) < 2:
        return None
    mean = sum(returns, Decimal(0)) / Decimal(len(returns))
    variance = sum((value - mean) ** 2 for value in returns) / Decimal(len(returns) - 1)
    return variance.sqrt()


def _ratio_of_mean(returns: tuple[Decimal, ...] | None, scale: Decimal | None, risk_free: Decimal | None) -> Decimal | None:
    if returns is None or scale is None or scale == 0 or risk_free is None:
        return None
    mean = sum(returns, Decimal(0)) / Decimal(len(returns))
    return (mean - risk_free) / scale


def _sortino(returns: tuple[Decimal, ...] | None, risk_free: Decimal | None) -> Decimal | None:
    if returns is None or len(returns) < 2 or risk_free is None:
        return None
    mean = sum(returns, Decimal(0)) / Decimal(len(returns))
    downside = sum(min(value - risk_free, Decimal(0)) ** 2 for value in returns) / Decimal(len(returns) - 1)
    if downside == 0:
        return None
    return (mean - risk_free) / downside.sqrt()


def _calmar(annualized: Decimal | None, drawdown: int | None, peak: int | None) -> Decimal | None:
    if annualized is None or drawdown is None or peak is None or drawdown == 0 or peak <= 0:
        return None
    return annualized / (Decimal(drawdown) / Decimal(peak))


def _turnover(traded: int | None, points: tuple[EquityPoint, ...]) -> Decimal | None:
    if traded is None or not points or any(point.equity_tao_rao is None for point in points):
        return None
    average = sum(point.equity_tao_rao or 0 for point in points) / Decimal(len(points))
    if average <= 0:
        return None
    return Decimal(traded) / average


def _exposure(exposed: int | None, span: int | None) -> Decimal | None:
    if exposed is None or span is None or span <= 0:
        return None
    return Decimal(exposed) / Decimal(span)


def _holding(trades: tuple[ClosedTrade, ...]) -> Decimal | None:
    if not trades or any(trade.hold_blocks is None for trade in trades):
        return None
    return Decimal(sum(trade.hold_blocks or 0 for trade in trades)) / Decimal(len(trades))


def _mean_impact(trades: tuple[ClosedTrade, ...]) -> Decimal | None:
    if not trades or any(trade.impact is None for trade in trades):
        return None
    return sum((trade.impact or Decimal(0) for trade in trades), Decimal(0)) / Decimal(len(trades))


def _attribution(trades: tuple[ClosedTrade, ...]) -> dict[int, int]:
    totals: dict[int, int] = {}
    for trade in trades:
        totals[trade.lifecycle_id] = totals.get(trade.lifecycle_id, 0) + trade.pnl_tao_rao
    return totals


def _concentration(notionals: dict[int, int | None] | None) -> int | None:
    if not notionals or any(value is None for value in notionals.values()):
        return None
    amounts = [value for value in notionals.values() if value is not None]
    total = sum(amounts)
    if total <= 0:
        return None
    return max(amounts) * 10_000 // total


def capacity_by_size(net_by_size_rao: dict[int, int]) -> int | None:
    """Largest stored quote size whose after-cost net is still positive.

    `Performance.capacity` stays empty. This curve is the size view the
    ranking report adds beside it.
    """
    positive = [size for size, net in net_by_size_rao.items() if net > 0]
    if not positive:
        return None
    return max(positive)


def spot_round_trip_return(
    initial_tao_rao: int | None,
    size_tao_rao: int | None,
    entry_spot_rao: int | None,
    exit_spot_rao: int | None,
) -> Decimal | None:
    """Return of holding the unspent cash and marking `size_tao_rao` at the two spots.

    Alpha at the entry spot is `size * 1e9 // entry_spot`. Exit value is `alpha * exit_spot // 1e9`.
    The fee and the runtime quote are not in this baseline.
    """
    if (
        initial_tao_rao is None
        or size_tao_rao is None
        or entry_spot_rao is None
        or exit_spot_rao is None
        or initial_tao_rao <= 0
        or size_tao_rao <= 0
        or size_tao_rao > initial_tao_rao
        or entry_spot_rao <= 0
        or exit_spot_rao < 0
    ):
        return None
    alpha = size_tao_rao * 1_000_000_000 // entry_spot_rao
    if alpha <= 0:
        return None
    end = initial_tao_rao - size_tao_rao + (alpha * exit_spot_rao) // 1_000_000_000
    return Decimal(end - initial_tao_rao) / Decimal(initial_tao_rao)


def exposure_ratio(hold_blocks: int | None, span_blocks: int | None) -> Decimal | None:
    """Share of the equity span spent in the round trip. One position, so the holds do not overlap."""
    if hold_blocks is None or span_blocks is None or span_blocks <= 0 or hold_blocks < 0:
        return None
    return Decimal(hold_blocks) / Decimal(span_blocks)


def _excess(total: Decimal | None, benchmark: tuple[EquityPoint, ...] | None) -> Decimal | None:
    if benchmark is None or total is None:
        return None
    start, end = _ends(benchmark)
    other = _ratio(end - start, start) if start is not None and end is not None else None
    if other is None:
        return None
    return total - other
