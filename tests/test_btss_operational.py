"""Operational checks that do not open the collector's tables.

A missing input stays missing. The same context hashes to the same signal id.
"""

import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy.engine import make_url

from app.api.btss_page import render_btss
from app.core.errors import ConfigError
from app.database.locks import lock_key
from app.strategy.breakout import BreakoutStrategy
from app.strategy.capital_flow import CapitalFlowStrategy
from app.strategy.contracts import (
    CandleBar,
    MarketSnapshot,
    PortfolioSnapshot,
    StrategyContext,
    SubnetIdentity,
    decision_id,
    signal_from,
)
from app.strategy.coverage import closed_starts
from app.strategy.liquidity import LiquidityStrategy
from app.strategy.mean_reversion import zscore
from app.strategy.ml import MachineLearningStrategy
from app.strategy.momentum import MomentumStrategy, _return
from app.strategy.publish import research_registry
from app.strategy.whale import WhaleStrategy

WHEN = datetime(2026, 11, 21, 15, 10, tzinfo=timezone.utc)


class _EmptySession:
    def get(self, model, key):
        del model, key
        return None


def _context(**changes) -> StrategyContext:
    identity = SubnetIdentity(
        lifecycle_id=1,
        netuid=1,
        mechanism=1,
        market_kind="alpha_amm",
        registered_at_block=1,
        ended_block=None,
        network="finney",
        spec_version=493,
        block_number=10,
        block_hash=None,
        event_time=WHEN,
        available_at=None,
        observed_at=WHEN,
        quality="complete",
    )
    market = MarketSnapshot(
        lifecycle_id=1,
        block_number=10,
        block_hash=None,
        event_time=WHEN,
        available_at=None,
        observed_at=WHEN,
        source_id="pool:10",
        tao_reserve_rao=1_000_000_000,
        alpha_reserve_rao=2_000_000_000,
        spot_price_rao=20,
        fee_rate=33,
        quality="complete",
    )
    context = StrategyContext(
        identity=identity,
        market=market,
        features=(),
        quotes=(),
        portfolio=PortfolioSnapshot(synthetic=False, observed=False, alpha_rao_by_lifecycle=None),
        as_of_block=10,
        as_of=WHEN,
        config_hash="config",
        input_version="btss-publish-v2",
    )
    if not changes:
        return context
    from dataclasses import replace

    return replace(context, **changes)


def test_a_missing_checkpoint_stays_not_ready() -> None:
    status, body = render_btss(
        _EmptySession(),
        lifecycle_id=None,
        action=None,
        strategy_id=None,
        status=None,
        cursor=None,
        limit=50,
    )
    assert status == 503
    assert "not_ready" in body
    assert "No strategy checkpoint." in body


def test_the_same_context_keeps_one_signal_id_and_execution_stays_off() -> None:
    context = _context()
    first = decision_id("hold_tao", "0", context)
    assert first == decision_id("hold_tao", "0", context)
    assert first != decision_id("hold_tao", "0", _context(as_of_block=11))
    decision = MomentumStrategy().evaluate(_context())
    signal = signal_from("hold_tao", "0", context, decision)
    assert signal.signal_id == first
    assert signal.execution_enabled is False
    assert signal.validation_status == "UNVALIDATED"


def test_a_later_bucket_cannot_enter_an_earlier_decision() -> None:
    start = datetime(2026, 11, 21, 15, 0, tzinfo=timezone.utc)
    current = start + timedelta(minutes=10)
    assert closed_starts((start, current), start + timedelta(minutes=5)) == (start,)


def test_a_missing_close_return_stays_missing() -> None:
    assert _return((100, 110), 1) == Decimal("0.1")
    assert _return((100, None), 1) is None
    assert _return((0, 110), 1) is None


def test_reversion_z_matches_the_sample_standard_deviation() -> None:
    prior = [100, 102, 98, 101]
    mean = sum((Decimal(value) for value in prior), Decimal(0)) / Decimal(4)
    variance = sum((Decimal(value) - mean) ** 2 for value in prior) / Decimal(3)
    expected = (Decimal(90) - mean) / variance.sqrt()
    assert zscore(prior, 90) == expected
    assert zscore([5, 5, 5], 5) is None


def test_withheld_volume_stale_candles_and_missing_flow_block() -> None:
    momentum = MomentumStrategy()
    momentum.validate_config({})
    closes = tuple(range(1, 41))
    assert momentum.evaluate(_context(closes_rao=closes, volumes_rao=(10,) * 39 + (None,), net_flow_rao=1)).blocked_reason == "missing:volume"
    breakout = BreakoutStrategy()
    breakout.validate_config({})
    stale = (CandleBar("spot_state", 2, 1, 2, 10, stale=True),)
    assert breakout.evaluate(_context(candles=stale, net_flow_rao=1)).blocked_reason == "stale"
    flow = CapitalFlowStrategy()
    flow.validate_config({})
    assert flow.evaluate(_context()).blocked_reason == "missing:15m"
    whale = WhaleStrategy()
    whale.validate_config({})
    assert whale.evaluate(_context()).blocked_reason == "missing:opening_reserve"


def test_liquidity_and_machine_learning_stay_unapproved() -> None:
    with pytest.raises(ConfigError):
        LiquidityStrategy().validate_config({})
    with pytest.raises(ConfigError):
        MachineLearningStrategy().validate_config({"enabled": True})
    assert "liquidity" not in research_registry()._entries
    assert "machine_learning" in research_registry()._entries


def test_strategy_and_collector_locks_are_different() -> None:
    assert lock_key("strategies") != lock_key("live_blocks")
    assert lock_key("strategies") != lock_key("analytics")


def test_the_strategy_command_without_run_does_not_connect(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BTIS_MODE", "test")
    monkeypatch.setenv("BTIS_DATABASE_URL", "postgresql://btis_writer@127.0.0.1:5432/btis_test")
    monkeypatch.delenv("BTIS_SERVICE", raising=False)
    from app.workers.strategies import main

    assert main([]) == 0


def test_an_interrupt_before_commit_exits_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url or not str(make_url(url).database or "").endswith("_test"):
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    monkeypatch.setenv("BTIS_MODE", "test")
    monkeypatch.setenv("BTIS_DATABASE_URL", url)
    monkeypatch.delenv("BTIS_SERVICE", raising=False)

    def stop_now(*args, **kwargs):
        del args, kwargs
        from app.strategy.publish import StrategyInterrupted

        raise StrategyInterrupted()

    monkeypatch.setattr("app.strategy.publish.publish", stop_now)
    from app.workers.strategies import main

    assert main(["--run"]) == 0
