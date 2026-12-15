"""Save and read one research configuration on strategy version 0.

A later save rewrites that row and its parameter rows. Stored signals keep their
version, so a rewrite is refused once a signal points at it. Nothing is marked VALIDATED.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ConfigError
from app.database.models.btss import Strategy, StrategyParameter, StrategySignal, StrategyVersion
from app.strategy.mean_reversion import RECOVERY_EXIT
from app.strategy.schema import Definition, Field, Normalized, definition, normalize

ORIGINS = frozenset({"HUMAN", "AI_ASSISTED", "OPTIMIZER"})
_VERSION = "0"


@dataclass(frozen=True)
class StoredConfiguration:
    version_id: int
    normalized: Normalized
    hypothesis: str | None
    origin: str | None


def save_configuration(
    session: Session,
    name: str,
    raw: dict[str, object],
    *,
    hypothesis: str,
    origin: str,
    saved_at: datetime,
) -> StrategyVersion:
    """Validate and store the configuration on version 0. A repeat of the same values returns that row."""
    normalized = normalize(name, raw)
    if normalized.version != _VERSION:
        raise ConfigError("definition version")
    text = _hypothesis(hypothesis)
    if origin not in ORIGINS:
        raise ConfigError("origin")
    strategy = _strategy(session, name)
    if strategy.validation_status != "UNVALIDATED" or strategy.status == "VALIDATED":
        raise ConfigError("validated")
    version = session.scalars(
        select(StrategyVersion).where(StrategyVersion.strategy_id == name, StrategyVersion.version == _VERSION)
    ).first()
    if version is None:
        version = StrategyVersion(
            strategy_id=name,
            version=_VERSION,
            code_hash=_VERSION,
            config_hash=normalized.canonical,
            created_at=saved_at,
            hypothesis=text,
            origin=origin,
            parent_version_id=None,
        )
        session.add(version)
        session.flush()
        _write_parameters(session, version.id, definition(name), normalized)
        return version
    rows = list(session.scalars(select(StrategyParameter).where(StrategyParameter.version_id == version.id)))
    if _unchanged(version, normalized, text, origin, rows):
        return version
    if _signal_count(session, version.id):
        raise ConfigError("signals_stored")
    version.config_hash = normalized.canonical
    version.hypothesis = text
    version.origin = origin
    for row in rows:
        session.delete(row)
    session.flush()
    _write_parameters(session, version.id, definition(name), normalized)
    return version


def load_configuration(session: Session, name: str) -> StoredConfiguration | None:
    """Read version 0. An empty legacy row uses the class default when its stored JSON matches."""
    version = session.scalars(
        select(StrategyVersion).where(StrategyVersion.strategy_id == name, StrategyVersion.version == _VERSION)
    ).first()
    if version is None:
        return None
    return _stored(session, version)


def load_version(session: Session, version_id: int) -> StoredConfiguration | None:
    """Read one stored version. The parameter rows stay the authority for that row."""
    version = session.get(StrategyVersion, version_id)
    if version is None:
        return None
    return _stored(session, version)


def insert_version(
    session: Session,
    name: str,
    raw: dict[str, object],
    *,
    hypothesis: str,
    origin: str,
    saved_at: datetime,
    parent_version_id: int | None,
    version_label: str,
) -> StrategyVersion:
    """Insert a new configuration row. This does not rewrite or select an existing row."""
    normalized = normalize(name, raw)
    if normalized.version != _VERSION:
        raise ConfigError("definition version")
    text = _hypothesis(hypothesis)
    if origin not in ORIGINS:
        raise ConfigError("origin")
    strategy = _strategy(session, name)
    if strategy.validation_status != "UNVALIDATED" or strategy.status == "VALIDATED":
        raise ConfigError("validated")
    taken = session.scalars(
        select(StrategyVersion).where(StrategyVersion.strategy_id == name, StrategyVersion.version == version_label)
    ).first()
    if taken is not None:
        raise ConfigError("version")
    version = StrategyVersion(
        strategy_id=name,
        version=version_label,
        code_hash=_VERSION,
        config_hash=normalized.canonical,
        created_at=saved_at,
        hypothesis=text,
        origin=origin,
        parent_version_id=parent_version_id,
    )
    session.add(version)
    session.flush()
    _write_parameters(session, version.id, definition(name), normalized)
    return version


def _stored(session: Session, version: StrategyVersion) -> StoredConfiguration:
    item = definition(version.strategy_id)
    stored_rows = list(session.scalars(select(StrategyParameter).where(StrategyParameter.version_id == version.id)))
    if not stored_rows:
        normalized = normalize(version.strategy_id, {})
        if version.config_hash != normalized.canonical:
            raise ConfigError("stored_configuration")
        return StoredConfiguration(version.id, normalized, version.hypothesis, version.origin)
    parameters = _decode(item, stored_rows)
    normalized = normalize(version.strategy_id, parameters)
    if normalized.canonical != version.config_hash:
        raise ConfigError("stored_configuration")
    return StoredConfiguration(version.id, normalized, version.hypothesis, version.origin)


def _strategy(session: Session, name: str) -> Strategy:
    strategy = session.get(Strategy, name)
    if strategy is not None:
        return strategy
    strategy = Strategy(id=name, name=name, status="RESEARCH", validation_status="UNVALIDATED")
    session.add(strategy)
    session.flush()
    return strategy


def _hypothesis(value: str) -> str:
    text = value.strip()
    if not text or "://" in text:
        raise ConfigError("hypothesis")
    return text


def _signal_count(session: Session, version_id: int) -> int:
    count = session.scalar(select(func.count()).select_from(StrategySignal).where(StrategySignal.version_id == version_id))
    return int(count or 0)


def _unchanged(
    version: StrategyVersion,
    normalized: Normalized,
    hypothesis: str,
    origin: str,
    rows: list[StrategyParameter],
) -> bool:
    if version.config_hash != normalized.canonical or version.hypothesis != hypothesis or version.origin != origin:
        return False
    if not rows:
        return False
    try:
        stored = _decode(definition(normalized.name), rows)
    except ConfigError:
        return False
    return stored == normalized.parameters


def _write_parameters(session: Session, version_id: int, item: Definition, normalized: Normalized) -> None:
    for field in item.fields:
        value_type, value_text = _encode(field, normalized.parameters[field.key])
        session.add(
            StrategyParameter(
                version_id=version_id,
                name=field.key,
                value_text=value_text,
                value_type=value_type,
                unit=field.unit,
            )
        )
    session.flush()


def _encode(field: Field, value: object) -> tuple[str, str]:
    if field.value_type == "integer":
        return "integer", str(value)
    if field.value_type == "decimal":
        return "decimal", format(value, "f")  # type: ignore[arg-type]
    if field.value_type == "boolean":
        return "boolean", "true" if value else "false"
    if field.value_type == "text":
        return "text", str(value)
    return "text", json.dumps(value, sort_keys=True, separators=(",", ":"))


def _decode(item: Definition, rows: list[StrategyParameter]) -> dict[str, object]:
    by_name = {row.name: row for row in rows}
    expected = {field.key for field in item.fields}
    missing = expected - set(by_name)
    # A row saved before exit_policy meant recovery. A missing stop stays off,
    # so an approved configuration does not start selling on its own.
    if item.name == "mean_reversion":
        optional = {"exit_policy", "stop_enabled"}
    elif item.name == "whale":
        optional = {"price_window_bars"}
    elif item.name == "regime":
        optional = {"label_window_bars"}
    else:
        optional = set()
    if set(by_name) - expected or not missing <= optional:
        raise ConfigError("stored_configuration")
    parameters: dict[str, object] = {}
    for field in item.fields:
        if field.key not in by_name and field.key == "exit_policy":
            parameters[field.key] = RECOVERY_EXIT
        elif field.key not in by_name and field.key == "stop_enabled":
            parameters[field.key] = False
        elif field.key not in by_name and field.key == "price_window_bars":
            parameters[field.key] = 64
        elif field.key not in by_name and field.key == "label_window_bars":
            parameters[field.key] = 64
        else:
            parameters[field.key] = _decode_value(field, by_name[field.key].value_text)
    return parameters


def _decode_value(field: Field, value_text: str) -> object:
    if field.value_type == "integer":
        return int(value_text)
    if field.value_type == "decimal":
        return Decimal(value_text)
    if field.value_type == "boolean":
        if value_text == "true":
            return True
        if value_text == "false":
            return False
        raise ConfigError("stored_configuration")
    if field.value_type == "text":
        return value_text
    loaded = json.loads(value_text)
    return loaded
