"""Dry-run code stays unsigned. A secret is refused and is not written into the log."""

from dataclasses import replace
from pathlib import Path

import pytest

from app.config.loader import _reject_env_key, _reject_secret_yaml
from app.core.errors import ConfigError
from app.execution.lifecycle import Machine, Order
from app.execution.policy import ExecutionPolicy, PolicyOutcome
from app.execution.unsigned import ObservedCall, prepare
from tests.test_btes_policy import WHEN, _request

OBSERVED = ObservedCall(hotkey="5ObservedHotkey", limit_price_rao=5_000_000, allow_partial=False)


def test_live_execution_and_key_material_are_refused() -> None:
    policy = ExecutionPolicy()
    blocked = prepare(policy, _request(live_submit=True), OBSERVED)
    assert blocked.call is None and blocked.reason == "execution_disabled"
    phrase = "one two three four five six seven eight nine ten eleven twelve"
    secret = prepare(policy, _request(), ObservedCall(hotkey=phrase, limit_price_rao=1, allow_partial=False))
    assert secret.call is None and secret.reason == "rejected_secret"
    hex_key = "ab" * 32
    hidden = prepare(policy, _request(), ObservedCall(hotkey=hex_key, limit_price_rao=1, allow_partial=False))
    assert hidden.call is None and hidden.reason == "rejected_secret"
    machine = Machine()
    step = machine.advance(policy, _request(), WHEN, ObservedCall(hotkey=phrase, limit_price_rao=1, allow_partial=False))
    assert step.order is not None and step.order.state == "VALIDATED"
    log = "\n".join(repr(event) for event in machine.events)
    assert phrase not in log and hex_key not in log
    built = prepare(policy, _request(), OBSERVED)
    assert built.call is not None and built.call.scale_bytes is None and built.call.signature is None
    with pytest.raises(ConfigError, match="scale_withheld"):
        replace(built.call, scale_bytes=b"\x00")
    with pytest.raises(ConfigError, match="unsigned"):
        replace(built.call, signature=b"\x00")
    with pytest.raises(ConfigError, match="execution_disabled"):
        replace(built.call, execution_enabled=True)
    with pytest.raises(ConfigError, match="execution_disabled"):
        PolicyOutcome(None, "validated", True)
    with pytest.raises(ConfigError, match="execution_disabled"):
        Order("decision", "VALIDATED", "validated", None, "needs_input", True)
    with pytest.raises(ConfigError, match="refusing"):
        _reject_env_key("BT_WALLET_MNEMONIC", "test")
    with pytest.raises(ConfigError, match="refusing"):
        _reject_secret_yaml({"private_key": "no"})


def test_the_package_cannot_sign_or_open_a_client() -> None:
    source = "\n".join(path.read_text() for path in Path("app/execution").glob("*.py"))
    for banned in (
        "import bittensor",
        "submit_",
        "sign_",
        "sim_swap",
        "os.environ",
        "Keypair",
        "create_engine",
        "session.execute",
        "BT_WALLET",
        "PRIVATE_KEY",
        "SECRET_SEED",
    ):
        assert banned not in source
    assert "execution_enabled=True" not in source
    assert "execution_enabled = True" not in source
