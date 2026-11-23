"""Record stored-run metrics and a reshuffle note. The risk-free rate stays unset."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.backtesting.metrics import EquityPoint, measure
from app.backtesting.robustness import NOTE, Robustness, describe
from app.core.errors import ConfigError
from app.database.models.btbs import BacktestEquityPoint, BacktestMetric, BacktestPosition, BacktestRun, BacktestWarning

METRICS_VERSION = "btbs-metrics-v1"


def record_sample(session: Session, run_id: int) -> Robustness:
    """Recompute the stored equity with no risk-free rate, and keep the reshuffle note."""
    run = session.get(BacktestRun, run_id)
    if run is None or run.status != "completed":
        raise ConfigError("completed run")
    points = _points(session, run_id)
    report = measure(points, risk_free_per_period=None)
    if report.sharpe is not None or report.sortino is not None:
        raise ConfigError("risk-free rate")
    _metric(session, run_id, "sharpe")
    _metric(session, run_id, "sortino")
    pnls = tuple(
        int(row.realized_pnl_rao)
        for row in session.scalars(
            select(BacktestPosition).where(
                BacktestPosition.run_id == run_id,
                BacktestPosition.realized_pnl_rao.is_not(None),
            )
        )
    )
    sample = describe(
        pnls,
        initial_tao_rao=0 if run.initial_capital_rao is None else int(run.initial_capital_rao),
        extra_fee_tao_rao=None,
        trades=(),
        reserve_tao_rao=None,
    )
    if sample.note != NOTE:
        raise ConfigError("resample note")
    existing = session.scalar(
        select(BacktestWarning).where(BacktestWarning.run_id == run_id, BacktestWarning.code == "resample")
    )
    if existing is None:
        session.add(BacktestWarning(run_id=run_id, code="resample", detail=sample.note))
        session.flush()
    elif existing.detail != sample.note:
        raise ConfigError("resample note")
    return sample


def _points(session: Session, run_id: int) -> tuple[EquityPoint, ...]:
    rows = session.scalars(
        select(BacktestEquityPoint)
        .where(BacktestEquityPoint.run_id == run_id)
        .order_by(BacktestEquityPoint.block_number)
    )
    points: list[EquityPoint] = []
    for row in rows:
        if row.block_number is None:
            raise ConfigError("equity block")
        equity = None if row.tao_equity_rao is None else int(row.tao_equity_rao)
        points.append(EquityPoint(row.block_number, equity))
    return tuple(points)


def _metric(session: Session, run_id: int, name: str) -> None:
    stored = session.scalar(
        select(BacktestMetric).where(BacktestMetric.run_id == run_id, BacktestMetric.name == name)
    )
    if stored is not None:
        if stored.applicable or stored.value is not None:
            raise ConfigError("risk-free rate")
        return
    session.add(
        BacktestMetric(
            run_id=run_id,
            name=name,
            definition_version=METRICS_VERSION,
            value=None,
            applicable=False,
        )
    )
    session.flush()
