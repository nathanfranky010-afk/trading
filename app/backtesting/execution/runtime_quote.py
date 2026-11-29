"""Settle a simulated order from a stored runtime quote. The output is the chain's integer, not a local curve."""

from __future__ import annotations

from dataclasses import dataclass

from app.blockchain.parse import FEE_RATE_DENOMINATOR
from app.blockchain.spec_gate import supported_versions
from app.database.models.base import RAO_PER_TAO
from app.processing.trades import execution_price_rao

MODEL_VERSION = "runtime-quote-v1"
SPECS = frozenset({491, 492, 493})


def accepted_specs() -> frozenset[int]:
    """Seeded parsers plus a spec bound from a stored COMPATIBLE decoder."""
    return frozenset(supported_versions())
DIRECTIONS = {"BUY": "tao_to_alpha", "SELL": "alpha_to_tao"}


@dataclass(frozen=True)
class QuoteRequest:
    """One runtime quote the simulation needs: exact size, at the decision block."""

    lifecycle_id: int
    netuid: int
    block_number: int
    direction: str
    size_rao: int


@dataclass(frozen=True)
class StoredQuote:
    """A `liquidity_estimates` row. Output and fee are the runtime integers for the input asset."""

    lifecycle_id: int
    block_number: int
    direction: str
    size_rao: int
    output_rao: int | None
    fee_rao: int | None


@dataclass(frozen=True)
class QuotedFill:
    status: str
    reason: str | None
    direction: str
    size_rao: int
    quote_block: int
    tao_rao: int | None = None
    alpha_rao: int | None = None
    fee_rao: int | None = None
    fee_asset: str | None = None
    price_rao: int | None = None
    spot_rao: int | None = None
    cost_vs_spot_rao: int | None = None
    fee_check: str = "unchecked"
    model_version: str = MODEL_VERSION


def settle_quote(
    request: QuoteRequest,
    quote: StoredQuote | None,
    *,
    market_kind: str,
    spec_version: int | None,
    fee_rate: int | None,
    spot_rao: int | None,
) -> QuotedFill:
    """Fill exactly `request.size_rao` from the quote at the decision block, or reject with a reason."""
    reject = _reject(request, quote, market_kind, spec_version)
    if reject is not None:
        return QuotedFill("rejected", reject, request.direction, request.size_rao, request.block_number, spot_rao=spot_rao)
    assert quote is not None and quote.output_rao is not None and quote.fee_rao is not None
    output = quote.output_rao
    fee = quote.fee_rao
    check = "unchecked" if fee_rate is None else ("match" if fee == (request.size_rao * fee_rate) // FEE_RATE_DENOMINATOR else "mismatch")
    if request.direction == "tao_to_alpha":
        tao, alpha, asset = request.size_rao, output, "TAO"
        price = execution_price_rao(request.size_rao - fee, output)
        cost = None if spot_rao is None else request.size_rao - (output * spot_rao) // RAO_PER_TAO
    else:
        tao, alpha, asset = output, request.size_rao, "ALPHA"
        price = execution_price_rao(output, request.size_rao)
        cost = None if spot_rao is None else (request.size_rao * spot_rao) // RAO_PER_TAO - output
    return QuotedFill(
        "filled",
        None,
        request.direction,
        request.size_rao,
        request.block_number,
        tao_rao=tao,
        alpha_rao=alpha,
        fee_rao=fee,
        fee_asset=asset,
        price_rao=price,
        spot_rao=spot_rao,
        cost_vs_spot_rao=cost,
        fee_check=check,
    )


def _reject(request: QuoteRequest, quote: StoredQuote | None, market_kind: str, spec_version: int | None) -> str | None:
    if spec_version not in accepted_specs():
        return "unsupported_spec"
    if market_kind == "root":
        return "root_not_amm"
    if market_kind != "alpha_amm":
        return "unsupported_market"
    if request.direction not in DIRECTIONS.values():
        return "unsupported_operation"
    if request.size_rao <= 0:
        return "zero_input"
    if quote is None:
        return "no_quote"
    if (quote.lifecycle_id, quote.block_number, quote.direction, quote.size_rao) != (
        request.lifecycle_id,
        request.block_number,
        request.direction,
        request.size_rao,
    ):
        return "quote_mismatch"
    if quote.output_rao is None or quote.fee_rao is None:
        return "incomplete_quote"
    if quote.output_rao == 0:
        return "insufficient_liquidity"
    return None
