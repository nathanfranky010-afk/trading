"""The BTSS adapter does not invent a size or a fill."""

from datetime import datetime, timezone

import pytest

from app.backtesting.adapters.btss import BtssStrategyAdapter
from app.backtesting.domain.intents import OrderIntent
from app.backtesting.interfaces.execution import UnconfiguredExecutionModel
from app.core.errors import ConfigError
from app.strategy.contracts import (
    CandleBar,
    MarketSnapshot,
    PortfolioSnapshot,
    StrategyContext,
    SubnetIdentity,
)
from app.strategy.protocol import UnconfiguredStrategy

WHEN = datetime(2026, 11, 19, tzinfo=timezone.utc)


def _context() -> StrategyContext:
    identity = SubnetIdentity(
        lifecycle_id=1,
        netuid=1,
        mechanism=1,
        market_kind="alpha_amm",
        registered_at_block=1,
        ended_block=None,
        network="finney",
        spec_version=491,
        block_number=10,
        block_hash=None,
        event_time=WHEN,
        available_at=None,
        observed_at=WHEN,
        quality="incomplete",
    )
    market = MarketSnapshot(
        lifecycle_id=1,
        block_number=10,
        block_hash=None,
        event_time=WHEN,
        available_at=None,
        observed_at=WHEN,
        source_id="pool:10",
        tao_reserve_rao=None,
        alpha_reserve_rao=None,
        spot_price_rao=None,
        fee_rate=None,
        quality="incomplete",
    )
    return StrategyContext(
        identity=identity,
        market=market,
        features=(),
        quotes=(),
        portfolio=PortfolioSnapshot(synthetic=True, observed=False, alpha_rao_by_lifecycle=None),
        as_of_block=10,
        as_of=WHEN,
        config_hash="config-empty",
        input_version="phase02",
        candles=(CandleBar("spot", 12, 12, 12, 1, block_number=11),),
    )


def test_adapter_keeps_size_empty_and_execution_off() -> None:
    intents = BtssStrategyAdapter(UnconfiguredStrategy()).on_event(_context())
    assert len(intents) == 1
    intent = intents[0]
    assert intent.action == "BLOCKED"
    assert intent.requested_size_rao is None
    assert intent.execution_enabled is False
    assert intent.explanation == ("no_rule_configured",)
    again = BtssStrategyAdapter(UnconfiguredStrategy()).on_event(_context())
    assert again[0].signal_id == intent.signal_id


def test_execution_cannot_be_enabled_and_the_model_does_not_price() -> None:
    with pytest.raises(ConfigError, match="execution"):
        OrderIntent(
            signal_id="x",
            strategy="unconfigured",
            version="0",
            as_of_block=10,
            as_of=WHEN,
            lifecycle_id=1,
            netuid=1,
            action="BUY",
            requested_size_rao=None,
            explanation=(),
            execution_enabled=True,
        )
    result = UnconfiguredExecutionModel().simulate(
        OrderIntent(
            signal_id="x",
            strategy="unconfigured",
            version="0",
            as_of_block=10,
            as_of=WHEN,
            lifecycle_id=1,
            netuid=1,
            action="BUY",
            requested_size_rao=None,
            explanation=(),
        )
    )
    assert result.status == "rejected"
    assert result.reason == "no_model_configured"
    assert result.fill_quantity_rao is None
    assert result.price_rao is None
    assert result.fee_rao is None


def test_backtesting_package_has_no_swap_formula() -> None:
    from app.core.submission_scan import fee_divisor_literal, prepare_source

    root = __import__("pathlib").Path(__file__).resolve().parents[1] / "app"
    package = root / "backtesting"
    banned = ("sim_swap", "import bittensor", ".execute(", "submit_")
    offenders: list[str] = []
    for path in package.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        relative = str(path.relative_to(root))
        if fee_divisor_literal(text):
            offenders.append(f"{path.name} contains 65535")
        prepared = prepare_source(text, relative)
        for token in banned:
            if token in prepared:
                offenders.append(f"{path.name} contains {token}")
    assert offenders == []
