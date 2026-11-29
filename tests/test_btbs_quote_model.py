"""runtime-quote-v1 fills: exact quoted size, fee identity cross-check, cost against spot. No database or chain."""

from __future__ import annotations

import pytest

from app.backtesting.execution.runtime_quote import QuoteRequest, StoredQuote, settle_quote

TAO = 1_000_000_000
BUY = QuoteRequest(7, 1, 9_547_568, "tao_to_alpha", 10 * TAO)
SELL = QuoteRequest(7, 1, 9_547_868, "alpha_to_tao", 1_706_627_097_776)


def _quote(request: QuoteRequest, output: int | None, fee: int | None) -> StoredQuote:
    return StoredQuote(request.lifecycle_id, request.block_number, request.direction, request.size_rao, output, fee)


def _settle(request: QuoteRequest, quote: StoredQuote | None, **overrides):
    options = {"market_kind": "alpha_amm", "spec_version": 492, "fee_rate": 33, "spot_rao": 5_853_871}
    options.update(overrides)
    return settle_quote(request, quote, **options)


def test_buy_uses_runtime_output_and_matches_fee_identity() -> None:
    # Values observed on btis_test run 10: 10 TAO into netuid 1 at block 9,547,568.
    fill = _settle(BUY, _quote(BUY, 1_706_627_097_776, 5_035_477))
    assert fill.status == "filled"
    assert fill.tao_rao == 10 * TAO
    assert fill.alpha_rao == 1_706_627_097_776
    assert fill.fee_asset == "TAO"
    assert fill.fee_check == "match"
    assert fill.price_rao == 5_856_560
    assert fill.cost_vs_spot_rao == 9_625_125
    assert fill.model_version == "runtime-quote-v1"


def test_sell_fee_is_in_alpha_and_cost_is_against_spot() -> None:
    fill = _settle(SELL, _quote(SELL, 9_980_762_630, 859_368_188), spot_rao=5_860_000)
    assert fill.status == "filled"
    assert fill.fee_asset == "ALPHA"
    assert fill.fee_check == "match"
    assert fill.tao_rao == 9_980_762_630
    assert fill.alpha_rao == SELL.size_rao
    assert fill.price_rao == (9_980_762_630 * TAO) // SELL.size_rao
    assert fill.cost_vs_spot_rao == (SELL.size_rao * 5_860_000) // TAO - 9_980_762_630


def test_fee_identity_mismatch_and_unchecked() -> None:
    assert _settle(BUY, _quote(BUY, 1_706_627_097_776, 5_035_478)).fee_check == "mismatch"
    assert _settle(BUY, _quote(BUY, 1_706_627_097_776, 5_035_477), fee_rate=None).fee_check == "unchecked"


def test_missing_spot_keeps_cost_empty() -> None:
    fill = _settle(BUY, _quote(BUY, 1_706_627_097_776, 5_035_477), spot_rao=None)
    assert fill.status == "filled"
    assert fill.cost_vs_spot_rao is None


@pytest.mark.parametrize(
    ("request_", "quote", "overrides", "reason"),
    [
        (BUY, _quote(BUY, 1, 1), {"spec_version": 496}, "unsupported_spec"),
        (BUY, _quote(BUY, 1, 1), {"spec_version": None}, "unsupported_spec"),
        (BUY, _quote(BUY, 1, 1), {"market_kind": "root"}, "root_not_amm"),
        (BUY, _quote(BUY, 1, 1), {"market_kind": "unknown"}, "unsupported_market"),
        (QuoteRequest(7, 1, 1, "stake", TAO), None, {}, "unsupported_operation"),
        (QuoteRequest(7, 1, 1, "tao_to_alpha", 0), None, {}, "zero_input"),
        (BUY, None, {}, "no_quote"),
        (BUY, StoredQuote(7, BUY.block_number + 1, BUY.direction, BUY.size_rao, 1, 1), {}, "quote_mismatch"),
        (BUY, StoredQuote(7, BUY.block_number, BUY.direction, TAO, 1, 1), {}, "quote_mismatch"),
        (BUY, _quote(BUY, None, 1), {}, "incomplete_quote"),
        (BUY, _quote(BUY, 1, None), {}, "incomplete_quote"),
        (BUY, _quote(BUY, 0, 1), {}, "insufficient_liquidity"),
    ],
)
def test_rejections_keep_values_empty(request_, quote, overrides, reason) -> None:
    fill = _settle(request_, quote, **overrides)
    assert fill.status == "rejected"
    assert fill.reason == reason
    assert fill.tao_rao is None and fill.alpha_rao is None and fill.fee_rao is None and fill.price_rao is None
