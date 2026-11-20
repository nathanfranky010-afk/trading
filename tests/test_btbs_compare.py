"""Aligned runs stay in input order. Profit does not assign a rank."""

from decimal import Decimal

import pytest

from app.backtesting.compare import StrategyRun, compare, sensitivity
from app.core.errors import ConfigError


def _run(name: str, **overrides: object) -> StrategyRun:
    values: dict[str, object] = {
        "name": name,
        "version": "1",
        "start_block": 10,
        "end_block": 12,
        "data_vintage": "spec-491",
        "subnet_ids": (7, 8),
        "initial_capital_rao": 1_000,
        "fee_rate": 33,
        "tao_reserve_rao": 500,
        "execution_model": "stake-event-spec491",
        "regime": "range",
        "net_pnl_tao_rao": -1,
        "total_return": Decimal("-0.01"),
        "attribution_tao_rao": {7: -1},
        "period_returns": (Decimal("0.1"), Decimal("-0.1")),
    }
    values.update(overrides)
    return StrategyRun(**values)  # type: ignore[arg-type]


def test_a_higher_profit_does_not_sort_the_pair() -> None:
    loss = _run("loss")
    gain = _run(
        "gain",
        net_pnl_tao_rao=50,
        total_return=Decimal("0.2"),
        attribution_tao_rao={7: 50},
        period_returns=(Decimal(0), Decimal(0)),
    )
    report = compare((loss, gain), evaluation="exploratory", config_hash="same")
    assert report.names == ("loss", "gain")
    assert report.ranked is None
    assert report.evaluation == "exploratory"
    assert report.pairs[0].return_diff == Decimal("-0.21")
    assert report.by_subnet[7]["loss"] == -1
    assert report.by_subnet[8]["gain"] is None
    assert report.by_regime["range"]["gain"] == 50
    assert report.pairs[0].difference_stderr == (Decimal("0.02").sqrt() / Decimal(2).sqrt())


def test_mismatched_controls_and_a_short_sample_stay_unranked() -> None:
    with pytest.raises(ConfigError, match="not aligned"):
        compare((_run("a"), _run("b", end_block=13)), evaluation="exploratory", config_hash="same")
    with pytest.raises(ConfigError, match="frozen"):
        compare(
            (_run("a", period_returns=None), _run("b", period_returns=None)),
            evaluation="locked_out_of_sample",
            config_hash="now",
            locked_hash="earlier",
        )
    locked = compare(
        (_run("a", period_returns=(Decimal("0.1"),)), _run("b", period_returns=(Decimal("0.1"),))),
        evaluation="locked_out_of_sample",
        config_hash="frozen",
        locked_hash="frozen",
    )
    assert locked.evaluation == "locked_out_of_sample"
    assert locked.pairs[0].difference_stderr is None
    assert sensitivity(_run("a", fee_rate=None), _run("b", fee_rate=33), factor="fee_rate") is None
    assert sensitivity(_run("a", tao_reserve_rao=None), _run("b"), factor="tao_reserve_rao") is None
    assert sensitivity(_run("a", fee_rate=33, net_pnl_tao_rao=10), _run("b", fee_rate=40, net_pnl_tao_rao=7), factor="fee_rate") == 3
