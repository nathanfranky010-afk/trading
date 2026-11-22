"""Hand-checked performance figures. An undefined ratio stays empty."""

from decimal import Decimal

from app.backtesting.metrics import ClosedTrade, EquityPoint, exposure_ratio, measure, spot_round_trip_return

TWO = Decimal(2)


def test_zero_trades_leave_trade_ratios_empty() -> None:
    report = measure((EquityPoint(1, 1_000), EquityPoint(2, 1_000)), rejected_orders=0)
    assert report.net_pnl_tao_rao == 0
    assert report.total_return == 0
    assert report.max_drawdown_tao_rao == 0
    assert report.drawdown_blocks == 0
    assert report.recovery_blocks == 0
    assert report.win_rate is None
    assert report.profit_factor is None
    assert report.expectancy_tao_rao is None
    assert report.fees_tao_rao is None
    assert report.gross_pnl_tao_rao is None
    assert report.sharpe is None
    assert report.annualized_return is None
    assert report.usd_return is None
    assert report.tail_loss_tao_rao is None
    assert report.capacity is None
    assert report.attribution_tao_rao == {}
    assert report.cash_excess_return == 0


def test_all_losses_are_a_zero_win_rate() -> None:
    trades = (
        ClosedTrade(7, -10, fee_tao_rao=1, hold_blocks=2),
        ClosedTrade(7, -20, fee_tao_rao=1, hold_blocks=4),
    )
    report = measure(
        (EquityPoint(0, 100), EquityPoint(1, 90), EquityPoint(2, 70)),
        trades,
    )
    assert report.net_pnl_tao_rao == -30
    assert report.gross_pnl_tao_rao == -28
    assert report.win_rate == 0
    assert report.profit_factor == 0
    assert report.average_win_tao_rao is None
    assert report.average_loss_tao_rao == Decimal(-15)
    assert report.expectancy_tao_rao == Decimal(-15)
    assert report.tail_loss_tao_rao == -20
    assert report.fees_tao_rao == 2
    assert report.holding_blocks == Decimal(3)
    assert report.attribution_tao_rao == {7: -30}


def test_flat_equity_has_zero_volatility_and_no_sharpe() -> None:
    report = measure((EquityPoint(0, 100), EquityPoint(1, 100), EquityPoint(2, 100)))
    assert report.total_return == 0
    assert report.volatility == 0
    assert report.sharpe is None
    assert report.sortino is None
    assert report.calmar is None


def test_negative_equity_stops_the_return_path() -> None:
    report = measure((EquityPoint(0, 100), EquityPoint(1, -50), EquityPoint(2, -40)))
    assert report.total_return == Decimal("-1.4")
    assert report.volatility is None
    assert report.sharpe is None
    assert report.max_drawdown_tao_rao == 150
    assert report.recovery_blocks is None
    assert report.usd_return is None


def test_a_supplied_risk_free_rate_is_required_for_sharpe() -> None:
    points = (EquityPoint(0, 1_000), EquityPoint(1, 1_100), EquityPoint(2, 990))
    without = measure(points)
    assert without.sharpe is None
    assert without.max_drawdown_tao_rao == 110
    assert without.recovery_blocks is None
    report = measure(points, risk_free_per_period=Decimal(0))
    assert report.sharpe == 0
    assert report.sortino == 0
    assert report.annualized_return is None
    usd = measure(
        (EquityPoint(0, 100, TWO), EquityPoint(1, 110, TWO)),
    )
    assert usd.usd_return == Decimal("0.1")
    missing = measure((EquityPoint(0, 100, TWO), EquityPoint(1, 110, None)))
    assert missing.usd_return is None
    excess = measure(points, benchmark=(EquityPoint(0, 100), EquityPoint(1, 110), EquityPoint(2, 121)))
    assert excess.benchmark_excess_return == excess.total_return - Decimal("0.21")


def test_sharpe_is_the_per_decision_ratio_and_is_not_annualized() -> None:
    report = measure(
        (EquityPoint(0, 100), EquityPoint(1, 150), EquityPoint(2, 120)),
        risk_free_per_period=Decimal(0),
        blocks_per_year=None,
    )
    returns = (Decimal("0.5"), Decimal("-0.2"))
    mean = sum(returns, Decimal(0)) / Decimal(len(returns))
    variance = sum((value - mean) ** 2 for value in returns) / Decimal(len(returns) - 1)
    assert report.sharpe == mean / variance.sqrt()
    assert report.annualized_return is None
    assert report.sortino is not None


def test_a_gain_with_no_loss_leaves_profit_factor_empty() -> None:
    report = measure(
        (EquityPoint(0, 100), EquityPoint(1, 110)),
        (ClosedTrade(1, 10, fee_tao_rao=1, hold_blocks=5),),
    )
    assert report.win_rate == 1
    assert report.profit_factor is None
    assert report.exposure is None


def test_spot_round_trip_uses_integer_spot_marks() -> None:
    # 10 TAO at spot 2e9 rao buys 5 alpha. Exit spot 2e9 marks those 5 alpha at 10 TAO.
    assert spot_round_trip_return(100 * 10**9, 10 * 10**9, 2_000_000_000, 2_000_000_000) == 0
    # Exit spot half the entry spot: 5 alpha mark at 5 TAO, portfolio ends at 95.
    assert spot_round_trip_return(100 * 10**9, 10 * 10**9, 2_000_000_000, 1_000_000_000) == Decimal("-0.05")
    assert spot_round_trip_return(100, None, 2, 2) is None
    assert exposure_ratio(150, 300) == Decimal("0.5")
    assert exposure_ratio(150, 0) is None
