"""Read-only BTSS queries. A missing checkpoint is not an empty strategy list."""

from __future__ import annotations

import base64
import json
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import CollectionCheckpoint, SystemHealth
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


def coverage(session: Session) -> dict[str, Any]:
    """Stored checkpoints and the latest strategy health row. Missing values stay None."""
    names = ("live_blocks", "analytics_candles", "analytics_flows", "analytics_whales")
    streams = dict(
        session.execute(
            select(CollectionCheckpoint.stream, CollectionCheckpoint.last_block).where(CollectionCheckpoint.stream.in_(names))
        ).all()
    )
    health = session.scalars(
        select(SystemHealth).where(SystemHealth.process == "strategies").order_by(SystemHealth.sampled_at.desc()).limit(1)
    ).first()
    return {
        "live_block": streams.get("live_blocks"),
        "candle_block": streams.get("analytics_candles"),
        "flow_block": streams.get("analytics_flows"),
        "whale_block": streams.get("analytics_whales"),
        "health_error": None if health is None else health.last_error,
        "health_at": None if health is None else health.sampled_at,
    }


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
    as_of_to: datetime | None = None,
) -> tuple[list[StrategySignal], str | None]:
    statement = _filtered(
        select(StrategySignal),
        lifecycle_id=lifecycle_id,
        action=action,
        strategy_id=strategy_id,
        status=status,
        as_of_from=as_of_from,
        as_of_to=as_of_to,
        session=session,
    ).order_by(StrategySignal.signal_id)
    if cursor is not None:
        statement = statement.where(StrategySignal.signal_id > cursor)
    rows = list(session.scalars(statement.limit(limit + 1)))
    page = rows[:limit]
    next_cursor = encode_cursor(page[-1].signal_id) if len(rows) > limit else None
    return page, next_cursor


def signal_groups(
    session: Session,
    *,
    lifecycle_id: int | None,
    strategy_id: str | None,
    status: str | None,
    as_of_from: datetime | None,
    as_of_to: datetime | None,
) -> list[tuple[str, list[str] | None, int]]:
    """Action, stored reasons, and count for the filter. The action filter is not applied."""
    statement = _filtered(
        select(StrategySignal.action, StrategySignal.reasons, func.count()),
        lifecycle_id=lifecycle_id,
        action=None,
        strategy_id=strategy_id,
        status=status,
        as_of_from=as_of_from,
        as_of_to=as_of_to,
        session=session,
    ).group_by(StrategySignal.action, StrategySignal.reasons)
    return [(action, reasons, count) for action, reasons, count in session.execute(statement)]


def _filtered(
    statement,
    *,
    lifecycle_id: int | None,
    action: str | None,
    strategy_id: str | None,
    status: str | None,
    as_of_from: datetime | None,
    as_of_to: datetime | None,
    session: Session,
):
    if lifecycle_id is not None:
        statement = statement.where(StrategySignal.lifecycle_id == lifecycle_id)
    if action is not None:
        statement = statement.where(StrategySignal.action == action)
    if status is not None:
        statement = statement.where(StrategySignal.validation_status == status)
    if as_of_from is not None:
        statement = statement.where(StrategySignal.as_of >= as_of_from)
    if as_of_to is not None:
        statement = statement.where(StrategySignal.as_of <= as_of_to)
    if strategy_id is not None:
        version_ids = session.scalars(
            select(StrategyVersion.id).where(StrategyVersion.strategy_id == strategy_id)
        ).all()
        if not version_ids:
            statement = statement.where(StrategySignal.signal_id.is_(None))
        else:
            statement = statement.where(StrategySignal.version_id.in_(version_ids))
    return statement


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
