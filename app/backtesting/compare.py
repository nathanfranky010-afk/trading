"""Compare runs that share one window and one cost. Nothing is ranked by profit."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from app.core.errors import ConfigError


@dataclass(frozen=True)
class StrategyRun:
    name: str
    version: str
    start_block: int
    end_block: int
    data_vintage: str
    subnet_ids: tuple[int, ...]
    initial_capital_rao: int
    fee_rate: int | None
    tao_reserve_rao: int | None
    execution_model: str
    regime: str
    net_pnl_tao_rao: int | None
    total_return: Decimal | None
    attribution_tao_rao: dict[int, int]
    period_returns: tuple[Decimal, ...] | None = None


@dataclass(frozen=True)
class PairDiff:
    left: str
    right: str
    return_diff: Decimal | None
    difference_stderr: Decimal | None


@dataclass(frozen=True)
class Comparison:
    evaluation: str
    names: tuple[str, ...]
    pairs: tuple[PairDiff, ...]
    by_regime: dict[str, dict[str, int | None]]
    by_subnet: dict[int, dict[str, int | None]]
    ranked: None = None


def compare(
    runs: tuple[StrategyRun, ...],
    *,
    evaluation: str,
    config_hash: str,
    locked_hash: str | None = None,
) -> Comparison:
    """Keep the input order. A locked run must carry the frozen config hash."""
    if evaluation not in {"exploratory", "locked_out_of_sample"}:
        raise ConfigError("unknown evaluation")
    if len(runs) < 2:
        raise ConfigError("a comparison needs two runs")
    if evaluation == "locked_out_of_sample" and config_hash != locked_hash:
        raise ConfigError("locked comparison does not match the frozen config")
    _aligned(runs)
    return Comparison(
        evaluation,
        tuple(run.name for run in runs),
        _pairs(runs),
        _regimes(runs),
        _subnets(runs),
        None,
    )


def sensitivity(left: StrategyRun, right: StrategyRun, *, factor: str) -> int | None:
    """Difference in net TAO for one changed control. A missing control stays empty."""
    if factor not in {"fee_rate", "tao_reserve_rao"}:
        raise ConfigError("unknown sensitivity")
    if factor == "fee_rate" and (left.fee_rate is None or right.fee_rate is None):
        return None
    if factor == "tao_reserve_rao" and (left.tao_reserve_rao is None or right.tao_reserve_rao is None):
        return None
    _aligned((left, right), vary=factor)
    if left.net_pnl_tao_rao is None or right.net_pnl_tao_rao is None:
        return None
    return left.net_pnl_tao_rao - right.net_pnl_tao_rao


def _aligned(runs: tuple[StrategyRun, ...], *, vary: str | None = None) -> None:
    first = runs[0]
    for run in runs[1:]:
        if (
            run.start_block != first.start_block
            or run.end_block != first.end_block
            or run.data_vintage != first.data_vintage
            or run.subnet_ids != first.subnet_ids
            or run.initial_capital_rao != first.initial_capital_rao
            or run.execution_model != first.execution_model
        ):
            raise ConfigError("runs are not aligned")
        if vary != "fee_rate" and run.fee_rate != first.fee_rate:
            raise ConfigError("runs are not aligned")
        if vary != "tao_reserve_rao" and run.tao_reserve_rao != first.tao_reserve_rao:
            raise ConfigError("runs are not aligned")


def _pairs(runs: tuple[StrategyRun, ...]) -> tuple[PairDiff, ...]:
    found: list[PairDiff] = []
    for index, left in enumerate(runs):
        for right in runs[index + 1 :]:
            diff = None
            if left.total_return is not None and right.total_return is not None:
                diff = left.total_return - right.total_return
            found.append(PairDiff(left.name, right.name, diff, _stderr(left.period_returns, right.period_returns)))
    return tuple(found)


def _stderr(left: tuple[Decimal, ...] | None, right: tuple[Decimal, ...] | None) -> Decimal | None:
    if left is None or right is None or len(left) != len(right) or len(left) < 2:
        return None
    gaps = tuple(a - b for a, b in zip(left, right))
    mean = sum(gaps, Decimal(0)) / Decimal(len(gaps))
    variance = sum((gap - mean) ** 2 for gap in gaps) / Decimal(len(gaps) - 1)
    return variance.sqrt() / Decimal(len(gaps)).sqrt()


def _regimes(runs: tuple[StrategyRun, ...]) -> dict[str, dict[str, int | None]]:
    table: dict[str, dict[str, int | None]] = {}
    for run in runs:
        table.setdefault(run.regime, {})[run.name] = run.net_pnl_tao_rao
    return table


def _subnets(runs: tuple[StrategyRun, ...]) -> dict[int, dict[str, int | None]]:
    table: dict[int, dict[str, int | None]] = {}
    for lifecycle_id in runs[0].subnet_ids:
        table[lifecycle_id] = {}
        for run in runs:
            table[lifecycle_id][run.name] = run.attribution_tao_rao.get(lifecycle_id)
    return table
