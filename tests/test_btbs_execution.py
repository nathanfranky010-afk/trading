"""Spec 491 settlements use the captured fee identity. Output is not computed from reserves."""

from app.backtesting.execution import resolve, settle
from app.backtesting.execution.spec491 import FORMULA_VERSION, ObservedSwap, Spec491StakeModel, settle_sequence

BUY_TAO = 3_989_600_000
BUY_FEE = 2_008_953
SELL_ALPHA_FIELD = 1_214_498_135
SELL_FEE = 611_865


def _swap(**overrides: object) -> ObservedSwap:
    values: dict[str, object] = {
        "network": "finney",
        "spec_version": 491,
        "block_number": 9_541_273,
        "operation": "alpha_buy",
        "market_kind": "alpha_amm",
        "gross_input_rao": BUY_TAO,
        "fee_rate": 33,
        "observed_fee_rao": BUY_FEE,
        "observed_output_rao": None,
        "tao_reserve_rao": None,
        "alpha_reserve_rao": None,
    }
    values.update(overrides)
    return ObservedSwap(**values)  # type: ignore[arg-type]


def test_captured_buy_fee_matches_and_output_stays_absent() -> None:
    result = settle(_swap())
    assert result.formula_version == FORMULA_VERSION
    assert result.fee_rao == BUY_FEE
    assert result.fee_asset == "TAO"
    assert result.input_net_rao == BUY_TAO - BUY_FEE
    assert result.output_rao is None
    assert result.execution_price_rao is None
    assert result.reason == "no_observed_output"
    assert result.quality == "not_observed"


def test_captured_sell_fee_matches() -> None:
    gross = SELL_ALPHA_FIELD + SELL_FEE
    result = settle(
        _swap(
            operation="alpha_sell",
            gross_input_rao=gross,
            observed_fee_rao=SELL_FEE,
        )
    )
    assert result.fee_rao == SELL_FEE
    assert result.fee_asset == "ALPHA"
    assert result.input_net_rao == SELL_ALPHA_FIELD
    assert result.output_rao is None


def test_truncation_and_a_supplied_output_are_distinct() -> None:
    truncated = settle(_swap(gross_input_rao=1, observed_fee_rao=0))
    assert truncated.fee_rao == 0
    assert truncated.output_rao is None
    supplied = settle(_swap(observed_output_rao=1_000))
    assert supplied.status == "observed"
    assert supplied.output_rao == 1_000
    assert supplied.execution_price_rao == ((BUY_TAO - BUY_FEE) * 1_000_000_000) // 1_000


def test_rejections_do_not_invent_a_fee_rate_or_a_fill() -> None:
    assert settle(_swap(fee_rate=None, observed_fee_rao=None)).reason == "missing_fee"
    assert settle(_swap(spec_version=492)).reason == "unsupported_spec"
    assert settle(_swap(market_kind="root")).reason == "root_not_amm"
    assert settle(_swap(observed_fee_rao=BUY_FEE + 1)).reason == "fee_mismatch"
    empty = settle(_swap(alpha_reserve_rao=0, observed_output_rao=1_000))
    assert empty.reason == "insufficient_liquidity"
    assert empty.output_rao is None
    assert resolve(_swap(spec_version=492)) is None
    assert resolve(_swap()) is not None


def test_a_sequence_does_not_rewrite_reserves() -> None:
    first = _swap(tao_reserve_rao=10, alpha_reserve_rao=20)
    second = _swap(tao_reserve_rao=10, alpha_reserve_rao=20, gross_input_rao=1, observed_fee_rao=0)
    results = settle_sequence(Spec491StakeModel(), (first, second))
    assert [row.reason for row in results] == ["no_observed_output", "no_observed_output"]
    assert first.tao_reserve_rao == 10
    assert second.alpha_reserve_rao == 20
    assert results[0].fee_rao == BUY_FEE
    assert results[1].fee_rao == 0
