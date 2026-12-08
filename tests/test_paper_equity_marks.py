"""A position on one subnet is marked when paper prices a buy on another."""

from __future__ import annotations

from app.backtesting.accounting.ledger import Ledger
from app.database.models.base import RAO_PER_TAO
from app.paper.signal import held_spot_prices, mark_held_spots

HELD = 7
BUY = 9
ALPHA = 2 * RAO_PER_TAO
OTHER_SPOT = 4 * RAO_PER_TAO
SIGNAL_SPOT = 3 * RAO_PER_TAO


def test_existing_position_on_another_subnet_is_marked() -> None:
    spots = mark_held_spots({HELD: ALPHA}, BUY, SIGNAL_SPOT, {HELD: OTHER_SPOT})
    assert spots == {HELD: OTHER_SPOT}
    book = Ledger()
    book.deposit("open", 10 * RAO_PER_TAO)
    book.post_buy("held", HELD, 2 * RAO_PER_TAO, ALPHA)
    equity = book.equity_tao_rao(spots)
    assert equity == (8 * RAO_PER_TAO) + (ALPHA * OTHER_SPOT) // RAO_PER_TAO
    assert book.equity_tao_rao(mark_held_spots({HELD: ALPHA}, BUY, SIGNAL_SPOT, {})) is None


def test_the_signal_subnet_keeps_its_reference_price() -> None:
    spots = mark_held_spots({HELD: ALPHA, BUY: RAO_PER_TAO}, BUY, SIGNAL_SPOT, {HELD: OTHER_SPOT, BUY: 99})
    assert spots[BUY] == SIGNAL_SPOT
    assert spots[HELD] == OTHER_SPOT
    assert mark_held_spots({HELD: 0, BUY: ALPHA}, BUY, SIGNAL_SPOT, {}) == {BUY: SIGNAL_SPOT}


def test_held_spots_are_read_at_the_signal_block() -> None:
    class Result:
        def all(self):
            return [(HELD, OTHER_SPOT), (8, None)]

    class Fake:
        def execute(self, statement):
            self.statement = statement
            return Result()

    session = Fake()
    assert held_spot_prices(session, [], 9674499) == {}
    prices = held_spot_prices(session, [HELD, 8], 9674499)
    assert prices == {HELD: OTHER_SPOT}
    params = session.statement.compile().params
    assert 9674499 in params.values()
    assert any(HELD in value for value in params.values() if isinstance(value, list))
