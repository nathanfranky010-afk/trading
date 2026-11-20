"""Read stored BTBS rows. These queries do not start a run."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.btss_read import dump_row
from app.database.models.btbs import (
    BacktestDataManifest,
    BacktestEquityPoint,
    BacktestFill,
    BacktestMetric,
    BacktestOptimizationTrial,
    BacktestOrder,
    BacktestRun,
    BacktestValidationFold,
    BacktestWarning,
)


def list_runs(
    session: Session,
    *,
    limit: int,
    cursor_id: int | None,
    started_from: datetime | None,
    started_to: datetime | None,
) -> tuple[list[BacktestRun], int | None]:
    query = select(BacktestRun).order_by(BacktestRun.id.desc())
    if cursor_id is not None:
        query = query.where(BacktestRun.id < cursor_id)
    if started_from is not None:
        query = query.where(BacktestRun.started_at >= started_from)
    if started_to is not None:
        query = query.where(BacktestRun.started_at <= started_to)
    rows = list(session.scalars(query.limit(limit + 1)).all())
    page = rows[:limit]
    nxt = page[-1].id if len(rows) > limit else None
    return page, nxt


def run_row(session: Session, run_id: int) -> BacktestRun | None:
    return session.get(BacktestRun, run_id)


def metrics(session: Session, run_id: int) -> list[BacktestMetric]:
    return list(session.scalars(select(BacktestMetric).where(BacktestMetric.run_id == run_id).order_by(BacktestMetric.id)).all())


def equity(session: Session, run_id: int) -> list[BacktestEquityPoint]:
    return list(
        session.scalars(select(BacktestEquityPoint).where(BacktestEquityPoint.run_id == run_id).order_by(BacktestEquityPoint.as_of, BacktestEquityPoint.id)).all()
    )


def trades(session: Session, run_id: int) -> list[dict[str, object]]:
    orders = list(session.scalars(select(BacktestOrder).where(BacktestOrder.run_id == run_id).order_by(BacktestOrder.id)).all())
    if not orders:
        return []
    fills = list(session.scalars(select(BacktestFill).where(BacktestFill.order_id.in_([order.id for order in orders]))).all())
    grouped: dict[int, list[BacktestFill]] = {}
    for fill in fills:
        grouped.setdefault(fill.order_id, []).append(fill)
    return [{**dump_row(order), "fills": [dump_row(fill) for fill in grouped.get(order.id, [])]} for order in orders]


def warnings(session: Session, run_id: int) -> list[BacktestWarning]:
    return list(session.scalars(select(BacktestWarning).where(BacktestWarning.run_id == run_id).order_by(BacktestWarning.id)).all())


def manifests(session: Session, run_id: int) -> list[BacktestDataManifest]:
    return list(session.scalars(select(BacktestDataManifest).where(BacktestDataManifest.run_id == run_id).order_by(BacktestDataManifest.id)).all())


def folds(session: Session, run_id: int) -> list[BacktestValidationFold]:
    return list(
        session.scalars(select(BacktestValidationFold).where(BacktestValidationFold.run_id == run_id).order_by(BacktestValidationFold.fold_index)).all()
    )


def trials(session: Session, run_id: int) -> list[BacktestOptimizationTrial]:
    return list(
        session.scalars(
            select(BacktestOptimizationTrial).where(BacktestOptimizationTrial.run_id == run_id).order_by(BacktestOptimizationTrial.trial_index)
        ).all()
    )
