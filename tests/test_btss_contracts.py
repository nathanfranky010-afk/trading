"""Strategy evaluation is a pure function of the supplied context."""

from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.core.errors import ConfigError
from app.strategy.contracts import (
    MarketSnapshot,
    PortfolioSnapshot,
    QuoteEstimate,
    StrategyContext,
    SubnetIdentity,
    pending_outcome,
    signal_from,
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
        tao_reserve_rao=10,
        alpha_reserve_rao=20,
        spot_price_rao=None,
        fee_rate=None,
        quality="incomplete",
    )
    return StrategyContext(
        identity=identity,
        market=market,
        features=(),
        quotes=(),
        portfolio=PortfolioSnapshot(synthetic=False, observed=False, alpha_rao_by_lifecycle=None),
        as_of_block=10,
        as_of=WHEN,
        config_hash="config-empty",
        input_version="v0",
    )


def test_replay_is_identical_and_cannot_execute() -> None:
    strategy = UnconfiguredStrategy()
    context = _context()
    assert strategy.validate_config({}) == "config-empty"
    first = signal_from(strategy.name, strategy.version, context, strategy.evaluate(context))
    second = signal_from(strategy.name, strategy.version, context, strategy.evaluate(context))
    assert first.signal_id == second.signal_id
    assert first.execution_enabled is False
    assert first.validation_status == "UNVALIDATED"
    assert first.decision.action == "BLOCKED"
    assert strategy.explain(first.decision) == ("no_rule_configured",)
    assert context.market.spot_price_rao is None
    outcome = pending_outcome(first.signal_id, "5m", "0", "no_horizon")
    assert outcome.pending is True
    assert outcome.gross_scenario_return is None
    assert outcome.net_scenario_return is None


def test_parameters_fail_before_evaluation() -> None:
    with pytest.raises(ConfigError):
        UnconfiguredStrategy().validate_config({"ema": 12})


def test_quote_keeps_a_missing_impact_null() -> None:
    quote = QuoteEstimate(
        lifecycle_id=1,
        block_number=10,
        direction="tao_to_alpha",
        size_rao=1000,
        output_rao=None,
        fee_rao=None,
        slippage_rao=None,
        price_impact=None,
        model_version="none",
        quoted_at=None,
        quality="withheld",
    )
    assert quote.price_impact is None


def test_evaluation_module_has_no_io() -> None:
    root = Path(__file__).resolve().parents[1] / "app" / "strategy"
    banned = ("import bittensor", "datetime.now", "socket", "session.add", ".execute(")
    offenders = []
    for path in (root / "contracts.py", root / "protocol.py", root / "eligibility.py"):
        text = path.read_text(encoding="utf-8")
        for token in banned:
            if token in text:
                offenders.append(f"{path.name} contains {token}")
    assert offenders == []
