"""An unsigned record copies the stored quote. It does not encode bytes or sign."""

import json
from pathlib import Path

from app.execution.policy import ExecutionPolicy
from app.execution.unsigned import CALL_HASHES, ObservedCall, prepare
from tests.test_btes_policy import SIZE, _request


def test_a_buy_and_a_sell_stay_unsigned() -> None:
    policy = ExecutionPolicy()
    observed = ObservedCall(hotkey="5ObservedHotkey", limit_price_rao=5_000_000, allow_partial=False)
    buy = prepare(policy, _request(), observed)
    assert buy.call is not None
    assert buy.reason == "unsigned"
    assert buy.call.complete is True
    assert buy.call.pallet == "SubtensorModule"
    assert buy.call.call_name == "add_stake_limit"
    assert buy.call.call_hash == CALL_HASHES["add_stake_limit"]
    assert buy.call.direction == "tao_to_alpha"
    assert buy.call.gross_input_rao == SIZE
    assert buy.call.output_rao == 1_000
    assert buy.call.scale_bytes is None
    assert buy.call.signature is None
    assert buy.call.execution_enabled is False
    assert buy.execution_enabled is False
    assert dict(buy.call.arguments)["amount_staked"] == SIZE
    assert dict(buy.call.arguments)["netuid"] == 1
    sell = prepare(
        policy,
        _request(action="SELL", quote_direction="alpha_to_tao", held_alpha_rao=SIZE, fee_rao=None, fee_rate=None),
        observed,
    )
    assert sell.call is not None
    assert sell.call.call_name == "remove_stake_limit"
    assert sell.call.direction == "alpha_to_tao"
    assert sell.call.fee_rao is None
    assert sell.call.intent_id != buy.call.intent_id
    again = prepare(policy, _request(), observed)
    assert again.call is not None and again.call.intent_id == buy.call.intent_id


def test_missing_arguments_and_rejections_do_not_encode() -> None:
    policy = ExecutionPolicy()
    withheld = prepare(policy, _request(), ObservedCall())
    assert withheld.call is not None
    assert withheld.reason == "missing_call_argument"
    assert withheld.call.complete is False
    assert withheld.call.scale_bytes is None
    assert dict(withheld.call.arguments)["hotkey"] is None
    assert dict(withheld.call.arguments)["limit_price"] is None
    assert dict(withheld.call.arguments)["amount_staked"] == SIZE
    refused = prepare(policy, _request(verdict="REJECT"))
    assert refused.call is None and refused.reason == "rejected"
    stale = prepare(policy, _request(quote_stale=True))
    assert stale.call is None and stale.reason == "stale_quote"
    unsupported = prepare(policy, _request(spec_version=494))
    assert unsupported.call is None and unsupported.reason == "unsupported_spec"
    secret = "one two three four five six seven eight nine ten eleven twelve"
    rejected = prepare(policy, _request(), ObservedCall(hotkey=secret, limit_price_rao=1, allow_partial=False))
    assert rejected.call is None and rejected.reason == "rejected_secret"
    assert secret not in repr(rejected)
    assert prepare(policy, _request(), ObservedCall(hotkey="5ObservedHotkey", limit_price_rao=-1, allow_partial=False)).reason == "invalid_limit"


def test_call_hashes_match_the_captured_metadata() -> None:
    for spec in (491, 492, 493):
        document = json.loads(Path(f"tests/fixtures/chain/metadata/spec-{spec}.json").read_text())
        calls = document["digests"]["calls"]
        assert calls["SubtensorModule.add_stake_limit"] == CALL_HASHES["add_stake_limit"]
        assert calls["SubtensorModule.remove_stake_limit"] == CALL_HASHES["remove_stake_limit"]


def test_the_builder_does_not_sign_or_submit() -> None:
    source = "\n".join(path.read_text() for path in Path("app/execution").glob("*.py"))
    for banned in ("bittensor", "submit_", "sign_", "sim_swap", "session.execute"):
        assert banned not in source
