"""In-memory dry-run gate. Nothing is signed, stored, or submitted."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from app.core.errors import ConfigError

POLICY_VERSION = "btes-policy-v1"
SPECS = frozenset({491, 492, 493})
FEE_DIVISOR = 65535
Status = Literal["VALIDATED"]


@dataclass(frozen=True)
class ExecutionPolicy:
    """Version tag for the dry-run gate. Caps are not given defaults."""

    version: str = POLICY_VERSION


@dataclass(frozen=True)
class ExecutionRequest:
    """Observed inputs. None means the value was not observed."""

    decision_id: str | None
    verdict: str | None
    decision_execution_enabled: bool
    signal_id: str | None
    signal_block: int | None
    expires_at: datetime | None
    evaluated_at: datetime | None
    lifecycle_id: int | None
    signal_lifecycle_id: int | None
    netuid: int | None
    signal_netuid: int | None
    block_number: int | None
    block_observed: bool
    spec_version: int | None
    action: str | None
    permitted_rao: int | None
    requested_rao: int | None
    strategy_watermark: int | None
    live_head: int | None
    liquidity_watermark: int | None
    quote_block: int | None
    quote_direction: str | None
    quote_size_rao: int | None
    quote_output_rao: int | None
    quote_slippage_rao: int | None
    quote_stale: bool | None
    slippage_limit_rao: int | None
    reserve_tao_rao: int | None
    free_tao_rao: int | None
    held_alpha_rao: int | None
    inclusion_fee_rao: int | None
    fee_rao: int | None
    fee_rate: int | None
    live_submit: bool = False


@dataclass(frozen=True)
class Intent:
    intent_id: str
    status: Status
    reason: str
    policy_version: str
    decision_id: str
    signal_id: str
    lifecycle_id: int
    netuid: int
    block_number: int
    action: str
    permitted_rao: int
    execution_enabled: bool = False

    def __post_init__(self) -> None:
        if self.execution_enabled:
            raise ConfigError("execution_disabled")
        if self.status != "VALIDATED":
            raise ConfigError("intent status")


@dataclass(frozen=True)
class PolicyOutcome:
    intent: Intent | None
    reason: str
    execution_enabled: bool = False

    def __post_init__(self) -> None:
        if self.execution_enabled:
            raise ConfigError("execution_disabled")


def evaluate(policy: ExecutionPolicy, request: ExecutionRequest) -> PolicyOutcome:
    """Return one validated intent, or a refusal with no intent. Execution stays false."""
    reason = _reason(request)
    if reason is not None:
        return PolicyOutcome(None, reason, False)
    assert request.decision_id is not None
    assert request.signal_id is not None
    assert request.lifecycle_id is not None
    assert request.netuid is not None
    assert request.block_number is not None
    assert request.action is not None
    assert request.permitted_rao is not None
    payload = {
        "action": request.action,
        "block": request.block_number,
        "decision_id": request.decision_id,
        "lifecycle_id": request.lifecycle_id,
        "permitted_rao": request.permitted_rao,
        "policy": policy.version,
        "signal_id": request.signal_id,
    }
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    intent = Intent(
        intent_id=digest,
        status="VALIDATED",
        reason="validated",
        policy_version=policy.version,
        decision_id=request.decision_id,
        signal_id=request.signal_id,
        lifecycle_id=request.lifecycle_id,
        netuid=request.netuid,
        block_number=request.block_number,
        action=request.action,
        permitted_rao=request.permitted_rao,
        execution_enabled=False,
    )
    return PolicyOutcome(intent, "validated", False)


def _reason(request: ExecutionRequest) -> str | None:
    if request.live_submit or request.decision_execution_enabled:
        return "execution_disabled"
    if request.verdict == "REJECT":
        return "rejected"
    if request.verdict not in {"APPROVE", "REDUCE"} or not request.decision_id:
        return "missing_decision"
    if not request.signal_id:
        return "missing_signal"
    if request.spec_version not in SPECS:
        return "unsupported_spec"
    if request.block_number is None or not request.block_observed:
        return "missing_block"
    if request.signal_block is None:
        return "missing_signal_block"
    if request.signal_block != request.block_number:
        return "signal_off_block"
    if request.strategy_watermark is None:
        return "no_strategy_checkpoint"
    if request.block_number > request.strategy_watermark:
        return "beyond_checkpoint"
    if request.live_head is None:
        return "missing_chain_checkpoint"
    if request.block_number > request.live_head:
        return "beyond_chain_head"
    if request.liquidity_watermark is None:
        return "missing_liquidity_checkpoint"
    if request.block_number > request.liquidity_watermark:
        return "stale_liquidity"
    if request.expires_at is None:
        return "missing_expiry"
    if request.evaluated_at is None or request.evaluated_at >= request.expires_at:
        return "stale"
    if request.action not in {"BUY", "SELL", "REDUCE"}:
        return "unsupported_action"
    if request.lifecycle_id is None or request.signal_lifecycle_id is None or request.netuid is None or request.signal_netuid is None:
        return "missing_subnet"
    if request.lifecycle_id != request.signal_lifecycle_id or request.netuid != request.signal_netuid:
        return "subnet_mismatch"
    if request.permitted_rao is None or request.permitted_rao <= 0 or request.requested_rao is None or request.requested_rao <= 0:
        return "missing_size"
    if request.permitted_rao > request.requested_rao:
        return "permit_exceeds_request"
    quote = _quote_reason(request)
    if quote is not None:
        return quote
    if request.action == "BUY":
        if request.reserve_tao_rao is None:
            return "missing_liquidity"
        if request.reserve_tao_rao < 0:
            return "invalid_quote"
        if request.permitted_rao > request.reserve_tao_rao:
            return "insufficient_liquidity"
    else:
        if request.held_alpha_rao is None:
            return "missing_position"
        if request.held_alpha_rao < request.permitted_rao:
            return "insufficient_alpha"
    if request.inclusion_fee_rao is None:
        return "missing_inclusion_fee"
    if request.inclusion_fee_rao < 0 or request.free_tao_rao is None or request.free_tao_rao < 0:
        return "missing_balance"
    required = request.inclusion_fee_rao if request.action != "BUY" else request.permitted_rao + request.inclusion_fee_rao
    if request.free_tao_rao < required:
        return "insufficient_tao"
    return _fee_reason(request)


def _quote_reason(request: ExecutionRequest) -> str | None:
    direction = {"BUY": "tao_to_alpha", "SELL": "alpha_to_tao", "REDUCE": "alpha_to_tao"}.get(request.action or "")
    if request.quote_stale is True:
        return "stale_quote"
    if (
        request.quote_block is None
        or request.quote_direction is None
        or request.quote_size_rao is None
        or request.quote_output_rao is None
        or request.quote_slippage_rao is None
        or request.quote_stale is None
    ):
        return "no_quote"
    if request.quote_block != request.block_number:
        return "quote_off_block"
    if request.quote_direction != direction or request.quote_size_rao < 0 or request.quote_output_rao < 0 or request.quote_slippage_rao < 0:
        return "invalid_quote"
    if request.quote_output_rao == 0:
        return "insufficient_liquidity"
    if request.quote_size_rao != request.permitted_rao:
        return "quote_mismatch"
    if request.slippage_limit_rao is None:
        return "missing_slippage_limit"
    if request.slippage_limit_rao < 0:
        return "invalid_limit"
    if request.quote_slippage_rao > request.slippage_limit_rao:
        return "slippage_limit"
    return None


def _fee_reason(request: ExecutionRequest) -> str | None:
    if request.fee_rao is None or request.fee_rate is None:
        if (request.fee_rao is not None and request.fee_rao < 0) or (request.fee_rate is not None and request.fee_rate < 0):
            return "invalid_fee"
        return None
    if request.fee_rate < 0 or request.fee_rao < 0 or request.permitted_rao is None:
        return "invalid_fee"
    if request.fee_rao != request.permitted_rao * request.fee_rate // FEE_DIVISOR:
        return "invalid_fee"
    return None
