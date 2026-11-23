"""Unsigned call record. SCALE bytes stay empty. Nothing is signed or submitted."""

from __future__ import annotations

from dataclasses import dataclass

from app.core.errors import ConfigError
from app.execution.policy import ExecutionPolicy, ExecutionRequest, evaluate

PALLET = "SubtensorModule"
CALL_HASHES = {
    "add_stake_limit": "59295ee2d5729b64",
    "remove_stake_limit": "ce74fe42d5433156",
}
CALL_SPECS = frozenset({491, 492, 493})
# Argument names in the order stored on decoded blocks in btis_test. Not a byte layout.
CALL_ARGUMENTS = {
    "tao_to_alpha": ("add_stake_limit", ("hotkey", "netuid", "amount_staked", "limit_price", "allow_partial")),
    "alpha_to_tao": ("remove_stake_limit", ("hotkey", "netuid", "amount_unstaked", "limit_price", "allow_partial")),
}


@dataclass(frozen=True)
class ObservedCall:
    """Fields a caller has already observed. None stays withheld."""

    hotkey: str | None = None
    limit_price_rao: int | None = None
    allow_partial: bool | None = None


@dataclass(frozen=True)
class UnsignedCall:
    intent_id: str
    pallet: str
    call_name: str
    call_hash: str
    spec_version: int
    netuid: int
    direction: str
    gross_input_rao: int
    output_rao: int
    slippage_rao: int
    fee_rao: int | None
    inclusion_fee_rao: int
    arguments: tuple[tuple[str, object], ...]
    complete: bool
    scale_bytes: None = None
    signature: None = None
    execution_enabled: bool = False

    def __post_init__(self) -> None:
        if self.scale_bytes is not None:
            raise ConfigError("scale_withheld")
        if self.signature is not None:
            raise ConfigError("unsigned")
        if self.execution_enabled:
            raise ConfigError("execution_disabled")


@dataclass(frozen=True)
class Prepared:
    call: UnsignedCall | None
    reason: str
    execution_enabled: bool = False

    def __post_init__(self) -> None:
        if self.execution_enabled:
            raise ConfigError("execution_disabled")


def prepare(policy: ExecutionPolicy, request: ExecutionRequest, observed: ObservedCall | None = None) -> Prepared:
    """Build one unsigned record from a passing intent. A refusal carries no call."""
    outcome = evaluate(policy, request)
    if outcome.intent is None or request.spec_version not in CALL_SPECS:
        return Prepared(None, outcome.reason, False)
    direction = "tao_to_alpha" if request.action == "BUY" else "alpha_to_tao"
    call_name, names = CALL_ARGUMENTS[direction]
    supplied = observed or ObservedCall()
    if supplied.hotkey is not None and _secret(supplied.hotkey):
        return Prepared(None, "rejected_secret", False)
    if supplied.limit_price_rao is not None and supplied.limit_price_rao < 0:
        return Prepared(None, "invalid_limit", False)
    values = _values(request, supplied)
    arguments = tuple((name, values[name]) for name in names)
    complete = all(value is not None for _name, value in arguments)
    assert request.netuid is not None
    assert request.permitted_rao is not None
    assert request.quote_output_rao is not None
    assert request.quote_slippage_rao is not None
    assert request.inclusion_fee_rao is not None
    assert request.spec_version is not None
    call = UnsignedCall(
        intent_id=outcome.intent.intent_id,
        pallet=PALLET,
        call_name=call_name,
        call_hash=CALL_HASHES[call_name],
        spec_version=request.spec_version,
        netuid=request.netuid,
        direction=direction,
        gross_input_rao=request.permitted_rao,
        output_rao=request.quote_output_rao,
        slippage_rao=request.quote_slippage_rao,
        fee_rao=request.fee_rao,
        inclusion_fee_rao=request.inclusion_fee_rao,
        arguments=arguments,
        complete=complete,
        scale_bytes=None,
        signature=None,
        execution_enabled=False,
    )
    return Prepared(call, "unsigned" if complete else "missing_call_argument", False)


def _secret(value: str) -> bool:
    if any(character.isspace() for character in value):
        return True
    lowered = value.lower()
    if any(word in lowered for word in ("mnemonic", "private", "seed")):
        return True
    body = value[2:] if lowered.startswith("0x") else value
    return len(body) >= 64 and all(character in "0123456789abcdefABCDEF" for character in body)


def _values(request: ExecutionRequest, observed: ObservedCall) -> dict[str, object]:
    amount_name = "amount_staked" if request.action == "BUY" else "amount_unstaked"
    hotkey = observed.hotkey if observed.hotkey else None
    return {
        "hotkey": hotkey,
        "netuid": request.netuid,
        amount_name: request.permitted_rao,
        "limit_price": observed.limit_price_rao,
        "allow_partial": observed.allow_partial,
    }
