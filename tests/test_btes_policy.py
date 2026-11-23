"""The dry-run gate stays in memory. A missing input refuses, and execution stays off."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.core.errors import ConfigError
from app.execution.policy import ExecutionPolicy, ExecutionRequest, Intent, evaluate

WHEN = datetime(2026, 11, 22, 19, tzinfo=timezone.utc)
TAO = 1_000_000_000
SIZE = 10 * TAO
FEE = SIZE * 33 // 65535


def _request(**changes) -> ExecutionRequest:
    values = dict(
        decision_id="decision",
        verdict="APPROVE",
        decision_execution_enabled=False,
        signal_id="sig",
        signal_block=10,
        expires_at=WHEN + timedelta(minutes=5),
        evaluated_at=WHEN,
        lifecycle_id=2,
        signal_lifecycle_id=2,
        netuid=1,
        signal_netuid=1,
        block_number=10,
        block_observed=True,
        spec_version=493,
        action="BUY",
        permitted_rao=SIZE,
        requested_rao=SIZE,
        strategy_watermark=10,
        live_head=12,
        liquidity_watermark=10,
        quote_block=10,
        quote_direction="tao_to_alpha",
        quote_size_rao=SIZE,
        quote_output_rao=1_000,
        quote_slippage_rao=0,
        quote_stale=False,
        slippage_limit_rao=0,
        reserve_tao_rao=20_000 * TAO,
        free_tao_rao=100 * TAO,
        held_alpha_rao=None,
        inclusion_fee_rao=0,
        fee_rao=FEE,
        fee_rate=33,
        live_submit=False,
    )
    values.update(changes)
    return ExecutionRequest(**values)


def test_the_same_approval_keeps_one_intent_and_cannot_execute() -> None:
    policy = ExecutionPolicy()
    first = evaluate(policy, _request())
    second = evaluate(policy, _request())
    assert first.intent is not None and second.intent is not None
    assert first.intent.intent_id == second.intent.intent_id
    assert first.intent.status == "VALIDATED"
    assert first.intent.permitted_rao == SIZE
    assert first.intent.execution_enabled is False
    assert first.execution_enabled is False
    assert first.intent.policy_version == "btes-policy-v1"
    blocked = evaluate(policy, _request(live_submit=True))
    assert blocked.intent is None
    assert blocked.reason == "execution_disabled"
    assert blocked.execution_enabled is False
    flagged = evaluate(policy, _request(decision_execution_enabled=True))
    assert flagged.intent is None and flagged.reason == "execution_disabled"
    with pytest.raises(ConfigError, match="execution_disabled"):
        Intent(
            intent_id="x",
            status="VALIDATED",
            reason="validated",
            policy_version="btes-policy-v1",
            decision_id="decision",
            signal_id="sig",
            lifecycle_id=2,
            netuid=1,
            block_number=10,
            action="BUY",
            permitted_rao=SIZE,
            execution_enabled=True,
        )


def test_a_rejection_and_a_missing_checkpoint_create_no_intent() -> None:
    policy = ExecutionPolicy()
    assert evaluate(policy, _request(verdict="REJECT")).reason == "rejected"
    assert evaluate(policy, _request(verdict="REJECT")).intent is None
    assert evaluate(policy, _request(verdict=None)).reason == "missing_decision"
    assert evaluate(policy, _request(spec_version=494)).reason == "unsupported_spec"
    assert evaluate(policy, _request(block_observed=False)).reason == "missing_block"
    assert evaluate(policy, _request(strategy_watermark=None)).reason == "no_strategy_checkpoint"
    assert evaluate(policy, _request(strategy_watermark=9)).reason == "beyond_checkpoint"
    assert evaluate(policy, _request(live_head=None)).reason == "missing_chain_checkpoint"
    assert evaluate(policy, _request(live_head=9)).reason == "beyond_chain_head"
    assert evaluate(policy, _request(liquidity_watermark=9)).reason == "stale_liquidity"
    assert evaluate(policy, _request(expires_at=None)).reason == "missing_expiry"
    assert evaluate(policy, _request(evaluated_at=WHEN + timedelta(minutes=5))).reason == "stale"
    assert evaluate(policy, _request(signal_netuid=2)).reason == "subnet_mismatch"
    for outcome in (
        evaluate(policy, _request(verdict="REJECT")),
        evaluate(policy, _request(spec_version=494)),
        evaluate(policy, _request(expires_at=None)),
    ):
        assert outcome.intent is None


def test_quote_balance_and_fee_fail_closed() -> None:
    policy = ExecutionPolicy()
    assert evaluate(policy, _request(quote_size_rao=None)).reason == "no_quote"
    assert evaluate(policy, _request(quote_output_rao=0)).reason == "insufficient_liquidity"
    assert evaluate(policy, _request(quote_size_rao=SIZE - 1)).reason == "quote_mismatch"
    assert evaluate(policy, _request(quote_slippage_rao=1)).reason == "slippage_limit"
    assert evaluate(policy, _request(slippage_limit_rao=None)).reason == "missing_slippage_limit"
    assert evaluate(policy, _request(quote_stale=True)).reason == "stale_quote"
    assert evaluate(policy, _request(reserve_tao_rao=SIZE - 1)).reason == "insufficient_liquidity"
    assert evaluate(policy, _request(inclusion_fee_rao=None)).reason == "missing_inclusion_fee"
    assert evaluate(policy, _request(free_tao_rao=None)).reason == "missing_balance"
    assert evaluate(policy, _request(free_tao_rao=SIZE - 1, inclusion_fee_rao=0)).reason == "insufficient_tao"
    assert evaluate(policy, _request(free_tao_rao=SIZE, inclusion_fee_rao=1)).reason == "insufficient_tao"
    covered = evaluate(policy, _request(free_tao_rao=SIZE + 1, inclusion_fee_rao=1))
    assert covered.intent is not None and covered.reason == "validated"
    assert evaluate(policy, _request(fee_rao=FEE + 1)).reason == "invalid_fee"
    withheld = evaluate(policy, _request(fee_rao=None, fee_rate=None))
    assert withheld.intent is not None and withheld.reason == "validated"
    reduced = evaluate(
        policy,
        _request(verdict="REDUCE", permitted_rao=SIZE // 2, quote_size_rao=SIZE // 2, fee_rao=None, fee_rate=None),
    )
    assert reduced.intent is not None and reduced.intent.permitted_rao == SIZE // 2
    sell = evaluate(
        policy,
        _request(
            action="SELL",
            quote_direction="alpha_to_tao",
            held_alpha_rao=SIZE,
            free_tao_rao=0,
            inclusion_fee_rao=0,
            fee_rao=None,
            fee_rate=None,
        ),
    )
    assert sell.intent is not None
    assert evaluate(policy, _request(action="SELL", quote_direction="alpha_to_tao", held_alpha_rao=None)).reason == "missing_position"


def test_the_package_does_not_sign_or_submit() -> None:
    source = "\n".join(path.read_text() for path in Path("app/execution").glob("*.py"))
    for banned in ("bittensor", "submit_", "sign_", "sim_swap", "extrinsic", "session.execute"):
        assert banned not in source
