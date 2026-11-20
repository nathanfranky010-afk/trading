"""Two spends cannot take the same TAO. Alpha moves only through an observed TAO leg."""

from decimal import Decimal

from app.backtesting.accounting.ledger import Ledger
from app.backtesting.multisubnet import (
    MarketWindow,
    Spend,
    concentration_bps,
    paired_correlation,
    rotate,
    settle,
)


def _book() -> Ledger:
    book = Ledger()
    book.deposit("in", 100)
    return book


def _windows() -> tuple[MarketWindow, ...]:
    return (
        MarketWindow(1, 7, 1, 10, 1_000),
        MarketWindow(2, 8, 1, None, 1_000),
        MarketWindow(3, 7, 11, None, 1_000),
    )


def test_the_second_strategy_cannot_spend_the_same_tao() -> None:
    book = _book()
    results = settle(
        book,
        _windows(),
        (
            Spend("beta", 2, 5, 60, 4),
            Spend("alpha", 1, 5, 60, 3),
        ),
    )
    assert [(row.strategy, row.status, row.tao_left_rao) for row in results] == [
        ("alpha", "observed", 40),
        ("beta", "rejected", 40),
    ]
    assert results[1].reason == "insufficient_tao"
    assert book.tao_balance() == 40
    assert book.alpha_balance(2) == 0
    book.reconcile()


def test_a_reused_netuid_and_a_rotation_stay_on_their_own_lifecycles() -> None:
    book = _book()
    closed = settle(book, _windows(), (Spend("alpha", 1, 12, 10, 1),))
    assert closed[0].reason == "lifecycle_closed"
    opened = settle(book, _windows(), (Spend("alpha", 3, 12, 10, 1),))
    assert opened[0].status == "observed"
    assert book.alpha_balance(1) == 0
    assert book.alpha_balance(3) == 1
    missing = settle(book, (MarketWindow(2, 8, 1, None, None),), (Spend("alpha", 2, 5, 10, 1),))
    assert missing[0].reason == "missing_liquidity"
    held = Ledger()
    held.deposit("in", 1_000)
    held.post_buy("open", 1, 100, 50)
    assert rotate(
        held,
        _windows(),
        source_lifecycle_id=1,
        dest_lifecycle_id=2,
        block=5,
        gross_alpha_rao=50,
        observed_tao_out_rao=None,
        observed_dest_alpha_rao=20,
    ) == "no_observed_output"
    assert held.alpha_balance(1) == 50
    assert held.alpha_balance(2) == 0
    assert rotate(
        held,
        _windows(),
        source_lifecycle_id=1,
        dest_lifecycle_id=2,
        block=5,
        gross_alpha_rao=50,
        observed_tao_out_rao=80,
        observed_dest_alpha_rao=20,
    ) == "rotated"
    assert held.alpha_balance(1) == 0
    assert held.alpha_balance(2) == 20
    assert held.tao_balance() == 900
    held.reconcile()
    assert paired_correlation((Decimal(1), Decimal(2)), (Decimal(1), Decimal(2))) == 1
    assert paired_correlation((Decimal(1), Decimal(1)), (Decimal(2), Decimal(3))) is None
    assert concentration_bps({1: 3, 2: None}) is None
    assert concentration_bps({1: 30, 2: 70}) == 7_000
