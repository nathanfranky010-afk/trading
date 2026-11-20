"""A rejected risk check leaves the ledger as it was."""

from app.backtesting.accounting.ledger import Ledger
from app.backtesting.risk import RiskOrder, RiskPolicy, check_order, exit_trigger


def _book() -> Ledger:
    book = Ledger()
    book.deposit("in", 1_000)
    book.post_buy("open", 7, 100, 50)
    return book


def _buy(**overrides: object) -> RiskOrder:
    values: dict[str, object] = {
        "side": "buy",
        "lifecycle_id": 7,
        "gross_tao_rao": 10,
        "alpha_out_rao": 5,
        "fee_rate": 33,
        "tao_reserve_rao": 1_000,
        "spot_rao": 1_000_000_000,
        "equity_tao_rao": 900,
        "peak_equity_tao_rao": 900,
    }
    values.update(overrides)
    return RiskOrder(**values)  # type: ignore[arg-type]


def test_rejections_keep_the_balances() -> None:
    book = _book()
    before = (book.tao_balance(), book.alpha_balance(7), list(book.legs))
    policy = RiskPolicy(
        max_order_tao_rao=20,
        max_position_alpha_rao=60,
        max_positions=1,
        max_concentration_bps=8_000,
        max_drawdown_tao_rao=50,
        max_loss_tao_rao=1,
        max_fee_rao=1,
        enforce_reserve=True,
    )
    assert check_order(_buy(), book, policy).allowed
    assert check_order(_buy(gross_tao_rao=21), book, policy).reason == "order_size"
    assert check_order(_buy(fee_rate=None), book, policy).reason == "missing_fee"
    assert check_order(_buy(fee_rate=20_000), book, policy).reason == "fee_cap"
    assert check_order(_buy(tao_reserve_rao=None), book, policy).reason == "missing_liquidity"
    assert check_order(_buy(tao_reserve_rao=0), book, policy).reason == "insufficient_liquidity"
    assert check_order(_buy(alpha_out_rao=20), book, policy).reason == "position_cap"
    assert check_order(_buy(lifecycle_id=8), book, policy).reason == "max_positions"
    assert check_order(_buy(spot_rao=None), book, RiskPolicy(max_concentration_bps=1)).reason == "missing_mark"
    halted = check_order(_buy(equity_tao_rao=800, peak_equity_tao_rao=900), book, policy)
    assert halted.reason == "drawdown_halt"
    assert check_order(RiskOrder("sell", 7, gross_alpha_rao=10), book, policy).allowed
    assert (book.tao_balance(), book.alpha_balance(7), book.legs) == before
    losing = _book()
    losing.post_sell("down", 7, 20, 30)
    assert check_order(_buy(), losing, RiskPolicy(max_loss_tao_rao=1)).reason == "loss_limit"


def test_a_stop_ignores_the_candle_extreme() -> None:
    assert exit_trigger(1_100, stop_rao=1_000, candle_low_rao=1) is None
    assert exit_trigger(900, stop_rao=1_000, candle_low_rao=None) == "stop"
    assert exit_trigger(None, stop_rao=1, candle_low_rao=0) is None
    assert exit_trigger(1_100, take_rao=1_000, candle_high_rao=None) == "take"
    assert exit_trigger(900, take_rao=1_000, candle_high_rao=5_000) is None
