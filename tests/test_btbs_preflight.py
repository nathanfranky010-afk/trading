"""Complete samples pass. One corruption produces one stable code. Missing stays missing."""

from datetime import datetime, timedelta, timezone

import pytest

from app.backtesting.validation.preflight import (
    BlockSample,
    CandleSample,
    EventSample,
    FxSample,
    HistorySample,
    LifecycleSample,
    PoolSample,
    PreflightFailure,
    TradeSample,
    WalletSample,
    preflight,
)

WHEN = datetime(2026, 11, 19, tzinfo=timezone.utc)


def _block(number: int, parent: str | None, **overrides: object) -> BlockSample:
    values: dict[str, object] = {
        "number": number,
        "block_hash": f"0x{number:04x}",
        "parent_hash": parent,
        "block_time": WHEN + timedelta(seconds=12 * (number - 10)),
        "spec_version": 491,
        "finalized": True,
    }
    values.update(overrides)
    return BlockSample(**values)  # type: ignore[arg-type]


def _complete() -> HistorySample:
    return HistorySample(
        blocks=(_block(10, "0x0009"), _block(11, "0x000a")),
        events=(EventSample(10, 0, "StakeAdded"),),
        lifecycles=(LifecycleSample(1, 7, 1, None, "alpha_amm"),),
        pools=(PoolSample(10, 1, 10, 20, 5, 33),),
        trades=(TradeSample(10, 0, 1, "tao_to_alpha", 1, True),),
        candles=(CandleSample(1, 10, "execution"),),
    )


def test_complete_sample_is_accepted() -> None:
    report = preflight(_complete(), "strict")
    assert report.codes == ()
    assert {cell.field: cell.grade for cell in report.cells}["spot_price_rao"] == "observed"
    assert report.cells[1].start_block == 10
    assert report.cells[1].end_block == 11
    assert report.cells[1].netuid == 7


@pytest.mark.parametrize(
    ("mutate", "code"),
    [
        (lambda sample: _with_blocks(sample, _block(10, "0x0009"), _block(10, "0x0009", block_hash="0x000b")), "duplicate_block"),
        (lambda sample: _with_blocks(sample, _block(10, "0x0009"), _block(12, "0x000a")), "missing_block"),
        (lambda sample: _with_blocks(sample, _block(10, "0x0009"), _block(11, "0xwrong")), "parent_mismatch"),
        (lambda sample: _with_blocks(sample, _block(10, "0x0009"), _block(11, None)), "missing_parent"),
        (lambda sample: _with_blocks(sample, _block(10, "0x0009", finalized=False), _block(11, "0x000a")), "non_finalized"),
        (lambda sample: _with_blocks(sample, _block(10, "0x0009", spec_version=None), _block(11, "0x000a")), "missing_spec"),
        (lambda sample: _with_blocks(sample, _block(10, "0x0009", spec_version=492), _block(11, "0x000a")), "unsupported_spec"),
        (lambda sample: _with_blocks(sample, _block(10, "0x0009"), _block(11, "0x000a", block_time=WHEN - timedelta(seconds=1))), "reversed_time"),
        (lambda sample: sample.__class__(**{**sample.__dict__, "events": (EventSample(10, 1, "ExtrinsicSuccess"), EventSample(10, 0, "ExtrinsicSuccess"))}), "reversed_event"),
        (lambda sample: sample.__class__(**{**sample.__dict__, "events": (EventSample(10, 0, "StakeAdded"), EventSample(10, 0, "StakeAdded"))}), "duplicate_event"),
        (lambda sample: _with_pools(sample, PoolSample(10, 1, -1, 20, 5, 33)), "negative_amount"),
        (lambda sample: _with_pools(sample, PoolSample(10, 1, 10, 20, 5, 33), PoolSample(10, 1, 11, 20, 5, 33)), "conflicting_reserve"),
        (lambda sample: sample.__class__(**{**sample.__dict__, "candles": (CandleSample(1, None, "execution"),)}), "unstamped_candle"),
        (lambda sample: sample.__class__(**{**sample.__dict__, "candles": (CandleSample(1, 10, "spot"), CandleSample(1, 10, "execution"))}), "mixed_candle"),
        (lambda sample: _with_pools(sample, PoolSample(10, 1, 10, 20, 5, 33), PoolSample(0, 1, 10, 20, 5, 33)), "lifecycle_outside"),
    ],
)
def test_one_corruption_has_one_code(mutate, code: str) -> None:
    with pytest.raises(PreflightFailure) as caught:
        preflight(mutate(_complete()), "strict")
    assert caught.value.codes == (code,)


def test_strict_rejects_a_missing_spot_without_writing_zero() -> None:
    sample = _with_pools(_complete(), PoolSample(10, 1, 10, 20, None, 33))
    with pytest.raises(PreflightFailure) as caught:
        preflight(sample, "strict")
    assert caught.value.codes == ("missing_spot",)
    assert sample.pools[0].spot_price_rao is None


def test_permissive_discloses_a_missing_spot_and_keeps_it_null() -> None:
    sample = _with_pools(_complete(), PoolSample(10, 1, 10, 20, None, 33))
    report = preflight(sample, "permissive")
    assert report.codes == ("missing_spot",)
    spot = next(cell for cell in report.cells if cell.field == "spot_price_rao")
    assert spot.grade == "withheld"
    assert sample.pools[0].spot_price_rao is None


def test_an_observed_zero_fee_is_not_rewritten() -> None:
    sample = _complete()
    sample = sample.__class__(
        **{**sample.__dict__, "trades": (TradeSample(10, 0, 1, "tao_to_alpha", 0, True),)}
    )
    report = preflight(sample, "strict")
    assert report.codes == ()
    assert sample.trades[0].fee_rao == 0


def test_permissive_still_rejects_a_duplicate_block() -> None:
    sample = _with_blocks(_complete(), _block(10, "0x0009"), _block(10, "0x0009", block_hash="0x000b"))
    with pytest.raises(PreflightFailure) as caught:
        preflight(sample, "permissive")
    assert caught.value.codes == ("duplicate_block",)


def test_provider_conflict_and_root_trade_are_hard() -> None:
    fx = _complete().__class__(
        **{
            **_complete().__dict__,
            "fx": (
                FxSample("a", WHEN, 100),
                FxSample("b", WHEN, 101),
            ),
        }
    )
    with pytest.raises(PreflightFailure) as caught:
        preflight(fx, "permissive")
    assert caught.value.codes == ("provider_conflict",)
    root = _complete().__class__(
        **{
            **_complete().__dict__,
            "lifecycles": (LifecycleSample(1, 0, 1, None, "root"),),
        }
    )
    with pytest.raises(PreflightFailure) as caught:
        preflight(root, "permissive")
    assert caught.value.codes == ("root_trade",)


def test_uncertain_fee_is_not_zero() -> None:
    sample = _complete().__class__(
        **{**_complete().__dict__, "trades": (TradeSample(10, 0, 1, "tao_to_alpha", None, False),)}
    )
    report = preflight(sample, "permissive")
    assert report.codes == ("uncertain_fee",)
    fee = next(cell for cell in report.cells if cell.field == "fee_rao")
    assert fee.grade == "withheld"
    assert sample.trades[0].fee_rao is None
    wallet = _complete().__class__(
        **{**_complete().__dict__, "wallets": (WalletSample(10, None),)}
    )
    assert preflight(wallet, "permissive").codes == ("incomplete_wallet",)


def _with_blocks(sample: HistorySample, *blocks: BlockSample) -> HistorySample:
    return sample.__class__(**{**sample.__dict__, "blocks": blocks})


def _with_pools(sample: HistorySample, *pools: PoolSample) -> HistorySample:
    return sample.__class__(**{**sample.__dict__, "pools": pools})
