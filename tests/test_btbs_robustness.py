"""One stored trade is described, not split into a train and a test."""

from app.backtesting.robustness import describe

INITIAL = 100_000_000_000
PNL = -19_248_739
FEE = 10_066_103
NOTIONAL = 10_000_000_000
RESERVE = 50_000 * 1_000_000_000


def test_one_trade_does_not_vary_and_does_not_become_a_fold() -> None:
    report = describe(
        (PNL,),
        initial_tao_rao=INITIAL,
        extra_fee_tao_rao=FEE,
        trades=((NOTIONAL, PNL),),
        reserve_tao_rao=RESERVE,
    )
    assert report.closed_trades == 1
    assert report.distinct_paths == 1
    assert report.path_drawdown_tao_rao == -PNL
    assert report.fee_haircut_ending_tao_rao == INITIAL + PNL - FEE
    assert report.reserve_ending_tao_rao == INITIAL + PNL
    assert "does not predict" in report.note


def test_a_missing_fee_or_reserve_stays_empty() -> None:
    bare = describe((PNL,), initial_tao_rao=INITIAL, extra_fee_tao_rao=None, trades=(), reserve_tao_rao=None)
    assert bare.fee_haircut_ending_tao_rao is None
    assert bare.reserve_ending_tao_rao is None
    empty = describe((), initial_tao_rao=INITIAL, extra_fee_tao_rao=FEE, trades=(), reserve_tao_rao=RESERVE)
    assert empty.closed_trades == 0
    assert empty.distinct_paths is None
    oversized = describe(
        (PNL,),
        initial_tao_rao=INITIAL,
        extra_fee_tao_rao=FEE,
        trades=((NOTIONAL, PNL),),
        reserve_tao_rao=NOTIONAL - 1,
    )
    assert oversized.reserve_ending_tao_rao is None
