"""One fixture path from an observed fee to a stored-simulation label. No chain call."""

from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.backtesting.accounting.ledger import Ledger
from app.backtesting.domain.intents import OrderIntent
from app.backtesting.execution import settle
from app.backtesting.execution.spec491 import ObservedSwap
from app.backtesting.interfaces.execution import UnconfiguredExecutionModel
from app.backtesting.metrics import EquityPoint, measure
from app.backtesting.multisubnet import MarketWindow, Spend, settle as spend
from app.backtesting.optimize import HoldoutSealed, Row, TrainView
from app.backtesting.risk import RiskOrder, RiskPolicy, check_order
from app.backtesting.walk import Observation, require_past
from app.core.errors import ConfigError

BUY_TAO = 3_989_600_000
BUY_FEE = 2_008_953
WHEN = datetime(2026, 11, 19, tzinfo=timezone.utc)


def test_a_fixture_path_stops_when_an_observation_is_missing() -> None:
    intent = OrderIntent(
        signal_id="x",
        strategy="probe",
        version="1",
        as_of_block=10,
        as_of=WHEN,
        lifecycle_id=7,
        netuid=7,
        action="BUY",
        requested_size_rao=None,
        explanation=(),
    )
    unpriced = UnconfiguredExecutionModel().simulate(intent)
    assert unpriced.reason == "no_model_configured"
    assert unpriced.fill_quantity_rao is None
    observed = settle(
        ObservedSwap(
            "finney",
            491,
            9_541_273,
            "alpha_buy",
            "alpha_amm",
            BUY_TAO,
            33,
            BUY_FEE,
            None,
            None,
            None,
        )
    )
    assert observed.fee_rao == BUY_FEE
    assert observed.output_rao is None
    book = Ledger()
    book.deposit("in", BUY_TAO)
    book.post_buy("supplied", 7, BUY_TAO, 1_000)
    book.reconcile()
    before = (book.tao_balance(), list(book.legs))
    rejected = check_order(
        RiskOrder("buy", 8, gross_tao_rao=1, alpha_out_rao=1, fee_rate=33),
        book,
        RiskPolicy(max_order_tao_rao=0),
    )
    assert rejected.reason == "order_size"
    assert (book.tao_balance(), book.legs) == before
    report = measure((EquityPoint(1, BUY_TAO), EquityPoint(2, book.tao_balance())))
    assert report.total_return == -1
    assert report.win_rate is None
    shared = Ledger()
    shared.deposit("in", 100)
    results = spend(
        shared,
        (MarketWindow(7, 7, 1, None, 1_000), MarketWindow(8, 8, 1, None, 1_000)),
        (Spend("beta", 8, 5, 60, 1), Spend("alpha", 7, 5, 60, 1)),
    )
    assert [row.status for row in results] == ["observed", "rejected"]
    assert shared.tao_balance() == 40
    shared.reconcile()
    with pytest.raises(ConfigError, match="future data"):
        require_past((Observation(3, 3, 1),), 3)
    with pytest.raises(HoldoutSealed):
        TrainView((Row(1, 1), Row(2, 2)), train_end=1).holdout()
    source = Path("app/api/app.py").read_text()
    assert '@app.post("/v1/backtests' not in source
    assert '@app.post("/btbs"' not in source
