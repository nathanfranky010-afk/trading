"""Configuration history. Version 0 is rewritten until a signal pins it. Later saves insert a new row."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConfigError
from app.database.models.btss import Strategy, StrategySelection, StrategyVersion
from app.strategy.configuration import (
    StoredConfiguration,
    _signal_count,
    insert_version,
    load_version,
    normalize,
    save_configuration,
)
from app.strategy.schema import definition


def append_configuration(
    session: Session,
    name: str,
    raw: dict[str, object],
    *,
    hypothesis: str,
    origin: str,
    saved_at: datetime,
) -> StrategyVersion:
    """Save a configuration. An unpinned version 0 is rewritten. A pinned row stays, and the new values are inserted."""
    latest = _latest(session, name)
    if latest is None or (latest.version == "0" and _signal_count(session, latest.id) == 0):
        return save_configuration(session, name, raw, hypothesis=hypothesis, origin=origin, saved_at=saved_at)
    normalized = normalize(name, raw)
    current = load_version(session, latest.id)
    text = hypothesis.strip()
    if (
        current is not None
        and current.normalized.canonical == normalized.canonical
        and latest.hypothesis == text
        and latest.origin == origin
    ):
        return latest
    if not latest.version.isdigit():
        raise ConfigError("version")
    return insert_version(
        session,
        name,
        raw,
        hypothesis=hypothesis,
        origin=origin,
        saved_at=saved_at,
        parent_version_id=latest.id,
        version_label=str(int(latest.version) + 1),
    )


def select_configuration(session: Session, name: str, version_id: int, selected_at: datetime) -> StrategySelection:
    """Pin one stored version for research. The strategy row stays UNVALIDATED."""
    definition(name)
    version = session.get(StrategyVersion, version_id)
    if version is None or version.strategy_id != name:
        raise ConfigError("version")
    strategy = session.get(Strategy, name)
    if strategy is None or strategy.validation_status != "UNVALIDATED" or strategy.status == "VALIDATED":
        raise ConfigError("validated")
    row = session.get(StrategySelection, name)
    if row is None:
        row = StrategySelection(strategy_id=name, version_id=version_id, selected_at=selected_at)
        session.add(row)
    else:
        row.version_id = version_id
        row.selected_at = selected_at
    session.flush()
    return row


def selected_configuration(session: Session, name: str) -> StoredConfiguration | None:
    row = session.get(StrategySelection, name)
    if row is None:
        return None
    return load_version(session, row.version_id)


def list_versions(session: Session, name: str) -> list[StrategyVersion]:
    definition(name)
    return list(
        session.scalars(select(StrategyVersion).where(StrategyVersion.strategy_id == name).order_by(StrategyVersion.id))
    )


def version_changes(session: Session, left_id: int, right_id: int) -> list[dict[str, object]]:
    left = load_version(session, left_id)
    right = load_version(session, right_id)
    if left is None or right is None:
        raise ConfigError("version")
    changes = []
    keys = sorted(set(left.normalized.parameters) | set(right.normalized.parameters))
    for key in keys:
        before = left.normalized.parameters.get(key)
        after = right.normalized.parameters.get(key)
        if before != after:
            changes.append({"key": key, "left": before, "right": after})
    return changes


def _latest(session: Session, name: str) -> StrategyVersion | None:
    rows = list(
        session.scalars(select(StrategyVersion).where(StrategyVersion.strategy_id == name).order_by(StrategyVersion.id))
    )
    return rows[-1] if rows else None
