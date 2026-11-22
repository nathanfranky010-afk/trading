"""Describe the uncertainty of a stored sample. These figures do not predict a later return."""

from __future__ import annotations

from dataclasses import dataclass

from app.backtesting.montecarlo import resample, stress_cost, stress_liquidity, summarize

DRAWS = 32
SEED = 0
NOTE = (
    "The reshuffle describes this sample. Reordering drops the dependence that comes from sharing one pool. "
    "It does not predict a later return. No parameter was selected on the stored run, so there is no search to correct."
)


@dataclass(frozen=True)
class Robustness:
    closed_trades: int
    distinct_paths: int | None
    path_drawdown_tao_rao: int | None
    fee_haircut_ending_tao_rao: int | None
    reserve_ending_tao_rao: int | None
    note: str


def describe(
    pnls_tao_rao: tuple[int, ...],
    *,
    initial_tao_rao: int,
    extra_fee_tao_rao: int | None,
    trades: tuple[tuple[int, int], ...],
    reserve_tao_rao: int | None,
) -> Robustness:
    """Reshuffle the closed trades and apply the supplied fee and reserve checks.

    Fewer than two closed trades cannot be split into a train segment and a test segment.
    Walk-forward selection is not applied to a stored result after the fact.
    `trades` rows are `(notional_tao_rao, pnl_tao_rao)` and must line up with `pnls_tao_rao`.
    """
    if not pnls_tao_rao:
        return Robustness(0, None, None, None, None, NOTE)
    paths = resample(pnls_tao_rao, method="shuffle", draws=DRAWS, seed=SEED)
    report = summarize(initial_tao_rao, paths)
    drawdowns = set(report.drawdowns_tao_rao)
    aligned = trades if len(trades) == len(pnls_tao_rao) else ()
    return Robustness(
        len(pnls_tao_rao),
        len(set(paths)),
        drawdowns.pop() if len(drawdowns) == 1 else None,
        stress_cost(initial_tao_rao, pnls_tao_rao, extra_fee_tao_rao),
        stress_liquidity(initial_tao_rao, aligned, reserve_tao_rao) if aligned else None,
        NOTE,
    )
