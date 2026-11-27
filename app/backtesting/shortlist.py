"""Walk-forward shortlist. Selection uses earlier blocks only. A missing quote stays a refusal.

15m and 1h are stored capital-flow windows. 4h is the rotation interval and has no flow series.
The result stays in research state. It does not validate a strategy.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal

from app.backtesting.montecarlo import resample, sample_drawdown, stress_cost
from app.backtesting.robustness import DRAWS, NOTE, SEED

FLOW_WINDOWS = frozenset({"15m", "1h"})
HYPOTHESES = ("15m", "1h", "4h")


@dataclass(frozen=True)
class Outcome:
    """One stored decision. `quote_net_rao` is the round-trip net after costs, or None when no fill was stored."""

    block: int
    lifecycle_id: int
    score: Decimal | None
    reserve_rao: int | None
    momentum: Decimal | None
    quote_net_rao: int | None
    refusal: str | None
    fee_rao: int | None
    active: bool


@dataclass(frozen=True)
class FoldReport:
    start: int
    end: int
    holdout: bool
    frozen: tuple[int, ...]
    joined: tuple[int, ...]
    left: tuple[int, ...]
    fills: int
    refusals: tuple[str, ...]
    net_pnl_rao: int | None
    cash_pnl_rao: int
    buy_hold_pnl_rao: int | None
    momentum_pnl_rao: int | None
    excess_vs_cash_rao: int | None
    excess_vs_buy_hold_rao: int | None
    spearman: Decimal | None
    sample_count: int
    uncertainty_drawdown_rao: tuple[int | None, int | None] | None
    fee_haircut_rao: int | None


@dataclass(frozen=True)
class Replay:
    hypothesis: str
    flow_coverage: bool
    embargo_blocks: int
    top_k: int
    status: str
    folds: tuple[FoldReport, ...]
    manifest_sha256: str
    note: str


def evaluate(
    outcomes: tuple[Outcome, ...],
    *,
    hypothesis: str,
    top_k: int,
    folds: tuple[tuple[int, int], ...],
    embargo_blocks: int,
    initial_tao_rao: int,
    block_length: int | None = None,
    extra_fee_rao: int | None = None,
) -> Replay:
    """Expanding train, then each test fold. The last fold is the holdout and does not choose `top_k`."""
    if hypothesis not in HYPOTHESES:
        raise ValueError("unknown hypothesis")
    if top_k < 1 or embargo_blocks < 0 or initial_tao_rao < 0:
        raise ValueError("top_k, embargo, and capital must be non-negative")
    if not folds or any(end < start for start, end in folds):
        raise ValueError("folds must be non-empty inclusive ranges")
    if any(folds[index][0] <= folds[index - 1][1] for index in range(1, len(folds))):
        raise ValueError("folds must be chronological")
    ordered = tuple(sorted(outcomes, key=lambda row: (row.block, row.lifecycle_id)))
    reports = tuple(
        _fold(
            ordered,
            start,
            end,
            index == len(folds) - 1,
            top_k,
            embargo_blocks,
            initial_tao_rao,
            block_length,
            extra_fee_rao,
        )
        for index, (start, end) in enumerate(folds)
    )
    body = {
        "hypothesis": hypothesis,
        "flow_coverage": hypothesis in FLOW_WINDOWS,
        "embargo_blocks": embargo_blocks,
        "top_k": top_k,
        "folds": [(start, end) for start, end in folds],
        "frozen": [list(report.frozen) for report in reports],
        "fills": [report.fills for report in reports],
        "refusals": [list(report.refusals) for report in reports],
        "net_pnl_rao": [report.net_pnl_rao for report in reports],
    }
    digest = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    return Replay(
        hypothesis,
        hypothesis in FLOW_WINDOWS,
        embargo_blocks,
        top_k,
        "research",
        reports,
        digest,
        "4h has no capital-flow series. " + NOTE if hypothesis == "4h" else NOTE,
    )


def _fold(
    outcomes: tuple[Outcome, ...],
    start: int,
    end: int,
    holdout: bool,
    top_k: int,
    embargo_blocks: int,
    initial_tao_rao: int,
    block_length: int | None,
    extra_fee_rao: int | None,
) -> FoldReport:
    cutoff = start - embargo_blocks
    train = [row for row in outcomes if row.block < cutoff and row.active and row.score is not None]
    frozen = _top(train, top_k, key="score")
    test = [row for row in outcomes if start <= row.block <= end]
    joined = tuple(sorted({row.lifecycle_id for row in test if row.lifecycle_id not in frozen and row.active}))
    left = tuple(sorted({row.lifecycle_id for row in test if row.lifecycle_id in frozen and not row.active}))
    chosen = [row for row in test if row.lifecycle_id in frozen and row.active]
    refusals = tuple(sorted({row.refusal for row in chosen if row.quote_net_rao is None and row.refusal}))
    filled = [row for row in chosen if row.quote_net_rao is not None]
    if not chosen or any(row.quote_net_rao is None for row in chosen):
        net = None
    else:
        net = sum(row.quote_net_rao for row in filled)
    cash = 0
    hold = _sum_rule(test, _top(train, len({row.lifecycle_id for row in train}) or 1, key="score"))
    momentum = _sum_rule(test, _top(train, top_k, key="momentum"))
    pairs = [(row.score, row.quote_net_rao) for row in filled if row.score is not None and row.quote_net_rao is not None]
    pnls = tuple(row.quote_net_rao for row in filled if row.quote_net_rao is not None)
    return FoldReport(
        start,
        end,
        holdout,
        frozen,
        joined,
        left,
        len(filled),
        refusals,
        net,
        cash,
        hold,
        momentum,
        None if net is None else net - cash,
        None if net is None or hold is None else net - hold,
        _spearman(pairs),
        len(filled),
        _uncertainty(pnls, initial_tao_rao, block_length),
        stress_cost(initial_tao_rao, pnls, extra_fee_rao) if pnls else None,
    )


def _top(rows: list[Outcome], count: int, *, key: str) -> tuple[int, ...]:
    if not rows or count < 1:
        return ()
    latest = max(row.block for row in rows)
    pool = [row for row in rows if row.block == latest and row.active]
    def sort_key(row: Outcome) -> tuple:
        value = row.score if key == "score" else row.momentum
        missing = value is None
        return (missing, Decimal(0) if value is None else -value, row.lifecycle_id)
    ordered = sorted(pool, key=sort_key)
    return tuple(row.lifecycle_id for row in ordered if (row.score if key == "score" else row.momentum) is not None)[:count]


def _sum_rule(test: list[Outcome], names: tuple[int, ...]) -> int | None:
    chosen = [row for row in test if row.lifecycle_id in names and row.active]
    if not chosen or any(row.quote_net_rao is None for row in chosen):
        return None
    return sum(int(row.quote_net_rao) for row in chosen)


def _spearman(pairs: list[tuple[Decimal, int]]) -> Decimal | None:
    if len(pairs) < 2:
        return None
    left = _ranks([value for value, _net in pairs])
    right = _ranks([Decimal(net) for _value, net in pairs])
    count = Decimal(len(pairs))
    mean_left = sum(left, Decimal(0)) / count
    mean_right = sum(right, Decimal(0)) / count
    cov = sum((x - mean_left) * (y - mean_right) for x, y in zip(left, right))
    scale_left = _sqrt(sum((x - mean_left) ** 2 for x in left))
    scale_right = _sqrt(sum((y - mean_right) ** 2 for y in right))
    if scale_left == 0 or scale_right == 0:
        return None
    return cov / (scale_left * scale_right)


def _sqrt(value: Decimal) -> Decimal:
    if value == 0:
        return Decimal(0)
    guess = value
    for _ in range(60):
        guess = (guess + value / guess) / 2
    return guess


def _ranks(values: list[Decimal]) -> list[Decimal]:
    order = sorted(range(len(values)), key=lambda index: (values[index], index))
    ranks = [Decimal(0)] * len(values)
    start = 0
    while start < len(order):
        stop = start
        while stop + 1 < len(order) and values[order[stop + 1]] == values[order[start]]:
            stop += 1
        average = Decimal(start + 1 + stop + 1) / 2
        for index in range(start, stop + 1):
            ranks[order[index]] = average
        start = stop + 1
    return ranks


def _uncertainty(
    pnls: tuple[int, ...],
    initial_tao_rao: int,
    block_length: int | None,
) -> tuple[int | None, int | None] | None:
    if block_length is None or len(pnls) < 2 or block_length > len(pnls):
        return None
    paths = resample(pnls, method="block", draws=DRAWS, seed=SEED, block_length=block_length)
    drawdowns = tuple(_path_drawdown(initial_tao_rao, path) for path in paths)
    return (sample_drawdown(drawdowns, 5), sample_drawdown(drawdowns, 95))


def _path_drawdown(initial: int, path: tuple[int, ...]) -> int:
    equity = initial
    peak = initial
    worst = 0
    for pnl in path:
        equity += pnl
        peak = max(peak, equity)
        worst = max(worst, peak - equity)
    return worst
