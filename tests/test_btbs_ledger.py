"""Every posted event still matches the legs. A rejected order posts nothing."""

from decimal import Decimal

import pytest

from app.backtesting.accounting.ledger import Ledger
from app.core.errors import ConfigError

SPOT = 1_000_000_000


def test_legs_match_balances_through_each_event() -> None:
    book = Ledger()
    book.deposit("in", 1_000)
    book.reconcile()
    book.post_buy("buy", 7, 100, 50)
    book.reconcile()
    assert book.tao_balance() == 900
    assert book.alpha_balance(7) == 50
    before = list(book.legs)
    book.reject("no")
    assert book.legs == before
    book.post_sell("partial", 7, 20, 30)
    book.reconcile()
    assert book.tao_balance() == 930
    assert book.alpha_balance(7) == 30
    assert book.realized_tao_rao == 30 - 40
    with pytest.raises(ConfigError, match="insufficient_alpha"):
        book.post_sell("short", 7, 31, 1)
    assert book.alpha_balance(7) == 30
    with pytest.raises(ConfigError, match="insufficient_tao"):
        book.withdraw("out", 931)
    assert book.tao_balance() == 930
    book.post_emission("skip", 7, 5, ownership_observed=False)
    assert book.alpha_balance(7) == 30
    book.post_emission("paid", 7, 5, ownership_observed=True)
    book.reconcile()
    assert book.alpha_balance(7) == 35
    assert book.equity_tao_rao({7: None}) is None
    assert book.unrealized_tao_rao(7, None) is None
    assert book.equity_usd({7: SPOT}, None) is None
    assert book.equity_tao_rao({7: SPOT}) == 930 + 35
    assert book.equity_usd({7: SPOT}, Decimal("2")) == Decimal("965") / Decimal("1000000000") * Decimal("2")
    book.liquidate("end", {7: None})
    assert book.alpha_balance(7) == 35
    book.liquidate("end", {7: SPOT})
    book.reconcile()
    assert book.alpha_balance(7) == 0
    assert book.tao_balance() == 965
    assert book.equity_tao_rao({}) == 965


def test_a_partial_fill_posts_the_fill_only() -> None:
    book = Ledger()
    book.deposit("in", 100)
    book.post_buy("part", 7, 40, 10)
    book.reconcile()
    assert book.tao_balance() == 60
    assert book.alpha_balance(7) == 10
    buy_debits = [leg.debit_rao for leg in book.legs if leg.ref == "part" and leg.asset == "TAO"]
    assert buy_debits == [40]
