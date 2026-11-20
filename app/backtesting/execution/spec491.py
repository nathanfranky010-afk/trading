"""Spec 491 stake fee identity. Output is taken from an observed event, not from a local curve."""

from __future__ import annotations

from dataclasses import dataclass

from app.blockchain.parse import FEE_RATE_DENOMINATOR
from app.processing.trades import execution_price_rao

FORMULA_VERSION = "stake-event-spec491-v1"


@dataclass(frozen=True)
class ObservedSwap:
    """One observed stake event plus the pool state the caller already has."""

    network: str
    spec_version: int
    block_number: int
    operation: str
    market_kind: str
    gross_input_rao: int
    fee_rate: int | None
    observed_fee_rao: int | None
    observed_output_rao: int | None
    tao_reserve_rao: int | None
    alpha_reserve_rao: int | None


@dataclass(frozen=True)
class SwapSettlement:
    status: str
    reason: str | None
    fee_rao: int | None
    fee_asset: str | None
    input_net_rao: int | None
    output_rao: int | None
    execution_price_rao: int | None
    quality: str
    formula_version: str


class Spec491StakeModel:
    """Fee check for spec 491. This model does not compute a swap output from reserves."""

    name = "stake-event-spec491"
    version = FORMULA_VERSION
    network = "finney"
    spec_version = 491
    operations = frozenset({"alpha_buy", "alpha_sell"})
    start_block = 0
    end_block = None

    def settle(self, request: ObservedSwap) -> SwapSettlement:
        rejected = _reject(request)
        if rejected is not None:
            return rejected
        assert request.fee_rate is not None
        fee = (request.gross_input_rao * request.fee_rate) // FEE_RATE_DENOMINATOR
        if request.observed_fee_rao is not None and request.observed_fee_rao != fee:
            return _result("rejected", "fee_mismatch", fee, _asset(request.operation), None, None, None, "not_observed")
        net = request.gross_input_rao - fee
        if request.observed_output_rao is None:
            return _result("rejected", "no_observed_output", fee, _asset(request.operation), net, None, None, "not_observed")
        if request.operation == "alpha_buy":
            price = execution_price_rao(net, request.observed_output_rao)
        else:
            price = execution_price_rao(request.observed_output_rao, request.gross_input_rao)
        return _result(
            "observed",
            None,
            fee,
            _asset(request.operation),
            net,
            request.observed_output_rao,
            price,
            "observed",
        )


def settle_sequence(
    model: Spec491StakeModel, requests: tuple[ObservedSwap, ...]
) -> tuple[SwapSettlement, ...]:
    """Settle in the given order. Reserves on the requests are not rewritten."""
    return tuple(model.settle(request) for request in requests)


def _reject(request: ObservedSwap) -> SwapSettlement | None:
    if request.network != "finney" or request.spec_version != 491:
        return _result("rejected", "unsupported_spec", None, None, None, None, None, "not_observed")
    if request.block_number < 0:
        return _result("rejected", "unsupported_range", None, None, None, None, None, "not_observed")
    if request.operation not in {"alpha_buy", "alpha_sell"}:
        return _result("rejected", "unsupported_operation", None, None, None, None, None, "not_observed")
    if request.market_kind == "root":
        return _result("rejected", "root_not_amm", None, None, None, None, None, "not_observed")
    if request.market_kind != "alpha_amm":
        return _result("rejected", "unsupported_market", None, None, None, None, None, "not_observed")
    if request.gross_input_rao < 0:
        return _result("rejected", "negative_amount", None, None, None, None, None, "not_observed")
    if request.gross_input_rao == 0:
        return _result("rejected", "zero_input", None, None, None, None, None, "not_observed")
    if request.operation == "alpha_buy" and request.alpha_reserve_rao == 0:
        return _result("rejected", "insufficient_liquidity", None, None, None, None, None, "not_observed")
    if request.operation == "alpha_sell" and request.tao_reserve_rao == 0:
        return _result("rejected", "insufficient_liquidity", None, None, None, None, None, "not_observed")
    if request.fee_rate is None:
        return _result("rejected", "missing_fee", None, None, None, None, None, "not_observed")
    return None


def _asset(operation: str) -> str:
    if operation == "alpha_buy":
        return "TAO"
    return "ALPHA"


def _result(
    status: str,
    reason: str | None,
    fee_rao: int | None,
    fee_asset: str | None,
    input_net_rao: int | None,
    output_rao: int | None,
    price_rao: int | None,
    quality: str,
) -> SwapSettlement:
    return SwapSettlement(
        status,
        reason,
        fee_rao,
        fee_asset,
        input_net_rao,
        output_rao,
        price_rao,
        quality,
        FORMULA_VERSION,
    )
