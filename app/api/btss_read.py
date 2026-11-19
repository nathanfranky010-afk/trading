"""Read-only BTSS queries. A missing checkpoint is not an empty strategy list."""

from __future__ import annotations

import base64
import json
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models.btss import (
    SignalFactor,
    SignalHistory,
    SignalOutcome,
    Strategy,
    StrategyCheckpoint,
    StrategyRun,
    StrategySignal,
    StrategyVersion,
)

ACTIONS = {"BUY", "HOLD", "REDUCE", "SELL", "NO_SIGNAL", "BLOCKED"}
STATUSES = {"UNVALIDATED", "VALIDATED"}
CONSUMER = "btss_registry"


def checkpoint(session: Session) -> StrategyCheckpoint | None:
    return session.get(StrategyCheckpoint, CONSUMER)


def strategies(session: Session) -> list[Strategy]:
    return list(session.scalars(select(Strategy).order_by(Strategy.id)))


def versions(session: Session, strategy_id: str) -> list[StrategyVersion] | None:
    if session.get(Strategy, strategy_id) is None:
        return None
    return list(
        session.scalars(
            select(StrategyVersion)
            .where(StrategyVersion.strategy_id == strategy_id)
            .order_by(StrategyVersion.id)
        )
    )


def runs(session: Session) -> list[StrategyRun]:
    return list(session.scalars(select(StrategyRun).order_by(StrategyRun.id)))


def signals(
    session: Session,
    *,
    lifecycle_id: int | None,
    action: str | None,
    strategy_id: str | None,
    status: str | None,
    as_of_from: datetime | None,
    cursor: str | None,
    limit: int,
) -> tuple[list[StrategySignal], str | None]:
    statement = select(StrategySignal).order_by(StrategySignal.signal_id)
    if lifecycle_id is not None:
        statement = statement.where(StrategySignal.lifecycle_id == lifecycle_id)
    if action is not None:
        statement = statement.where(StrategySignal.action == action)
    if status is not None:
        statement = statement.where(StrategySignal.validation_status == status)
    if as_of_from is not None:
        statement = statement.where(StrategySignal.as_of >= as_of_from)
    if strategy_id is not None:
        version_ids = session.scalars(
            select(StrategyVersion.id).where(StrategyVersion.strategy_id == strategy_id)
        ).all()
        statement = statement.where(StrategySignal.version_id.in_(version_ids))
    if cursor is not None:
        statement = statement.where(StrategySignal.signal_id > cursor)
    rows = list(session.scalars(statement.limit(limit + 1)))
    page = rows[:limit]
    next_cursor = encode_cursor(page[-1].signal_id) if len(rows) > limit else None
    return page, next_cursor


def factors(session: Session, signal_id: str) -> list[SignalFactor] | None:
    if session.get(StrategySignal, signal_id) is None:
        return None
    return list(session.scalars(select(SignalFactor).where(SignalFactor.signal_id == signal_id).order_by(SignalFactor.name)))


def outcomes(session: Session, signal_id: str) -> list[SignalOutcome] | None:
    if session.get(StrategySignal, signal_id) is None:
        return None
    return list(
        session.scalars(select(SignalOutcome).where(SignalOutcome.signal_id == signal_id).order_by(SignalOutcome.id))
    )


def history(session: Session, signal_id: str) -> list[SignalHistory] | None:
    if session.get(StrategySignal, signal_id) is None:
        return None
    return list(
        session.scalars(
            select(SignalHistory).where(SignalHistory.signal_id == signal_id).order_by(SignalHistory.id)
        )
    )


def encode_cursor(signal_id: str) -> str:
    return base64.urlsafe_b64encode(json.dumps({"v": signal_id}).encode()).decode()


def dump_row(row: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    for column in row.__table__.columns:
        value = getattr(row, column.name)
        if isinstance(value, Decimal):
            value = str(value)
        elif isinstance(value, datetime):
            value = utc_text(value)
        payload[column.name] = value
    return payload


def utc_text(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()
