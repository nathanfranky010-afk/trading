"""Strategy settings documents. Saving uses the version 0 store. Evaluation is not run here."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.api.btss_read import checkpoint, coverage
from app.core.errors import ConfigError
from app.strategy.configuration import load_configuration, load_version, save_configuration
from app.strategy.lineage import append_configuration, list_versions, select_configuration, selected_configuration, version_changes
from app.strategy.schema import catalog, definition, normalize

_REJECTED = frozenset({"validation_status", "execution_enabled"})


def list_settings(session: Session) -> dict[str, Any]:
    rows = []
    for item in catalog():
        stored = load_configuration(session, item.name)
        selected = selected_configuration(session, item.name)
        rows.append(
            {
                "name": item.name,
                "version": item.version,
                "stored": stored is not None,
                "canonical": None if stored is None else stored.normalized.canonical,
                "selected_version_id": None if selected is None else selected.version_id,
                "validation_status": "UNVALIDATED",
                "execution_enabled": False,
            }
        )
    return {"rows": rows, "execution_enabled": False}


def read_settings(session: Session, name: str) -> dict[str, Any]:
    item = definition(name)
    stored = load_configuration(session, name)
    return {
        "name": item.name,
        "version": item.version,
        "validation_status": "UNVALIDATED",
        "execution_enabled": False,
        "fields": [_field(field) for field in item.fields],
        "fixed": [{"name": rule.name, "statement": rule.statement} for rule in item.fixed],
        "context": [{"name": reading.name, "statement": reading.statement} for reading in item.context],
        "stored": None if stored is None else _stored(stored),
    }


def validate_settings(name: str, parameters: dict[str, Any]) -> dict[str, Any]:
    normalized = normalize(name, parameters)
    return {
        "name": normalized.name,
        "version": normalized.version,
        "canonical": normalized.canonical,
        "parameters": _plain(normalized.parameters),
        "validation_status": "UNVALIDATED",
        "execution_enabled": False,
    }


def write_settings(
    session: Session,
    name: str,
    parameters: dict[str, Any],
    *,
    hypothesis: str,
    origin: str,
    saved_at: datetime,
) -> dict[str, Any]:
    version = save_configuration(
        session,
        name,
        parameters,
        hypothesis=hypothesis,
        origin=origin,
        saved_at=saved_at,
    )
    stored = load_version(session, version.id)
    chosen = selected_configuration(session, name)
    return {
        "version_id": version.id,
        "version": version.version,
        "parent_version_id": version.parent_version_id,
        "selected": chosen is not None and chosen.version_id == version.id,
        "configuration": None if stored is None else _stored(stored),
        "validation_status": "UNVALIDATED",
        "execution_enabled": False,
    }


def append_settings(
    session: Session,
    name: str,
    parameters: dict[str, Any],
    *,
    hypothesis: str,
    origin: str,
    saved_at: datetime,
) -> dict[str, Any]:
    version = append_configuration(
        session,
        name,
        parameters,
        hypothesis=hypothesis,
        origin=origin,
        saved_at=saved_at,
    )
    stored = load_version(session, version.id)
    chosen = selected_configuration(session, name)
    return {
        "version_id": version.id,
        "version": version.version,
        "parent_version_id": version.parent_version_id,
        "selected": chosen is not None and chosen.version_id == version.id,
        "configuration": None if stored is None else _stored(stored),
        "validation_status": "UNVALIDATED",
        "execution_enabled": False,
    }


def history_settings(session: Session, name: str) -> dict[str, Any]:
    rows = []
    versions = list_versions(session, name)
    chosen = selected_configuration(session, name)
    for index, version in enumerate(versions):
        stored = load_version(session, version.id)
        changes: list[dict[str, Any]] = []
        if index:
            changes = [_plain_change(item) for item in version_changes(session, versions[index - 1].id, version.id)]
        rows.append(
            {
                "version_id": version.id,
                "version": version.version,
                "parent_version_id": version.parent_version_id,
                "origin": version.origin,
                "hypothesis": version.hypothesis,
                "canonical": None if stored is None else stored.normalized.canonical,
                "selected": chosen is not None and chosen.version_id == version.id,
                "changes": changes,
                "validation_status": "UNVALIDATED",
                "execution_enabled": False,
            }
        )
    return {"name": name, "rows": rows, "execution_enabled": False}


def compare_settings(session: Session, name: str, parameters: dict[str, Any]) -> dict[str, Any]:
    candidate = normalize(name, parameters)
    stored = load_configuration(session, name)
    stored_canonical = None if stored is None else stored.normalized.canonical
    return {
        "name": name,
        "stored_canonical": stored_canonical,
        "candidate_canonical": candidate.canonical,
        "same": stored_canonical == candidate.canonical,
        "execution_enabled": False,
    }


def select_settings(session: Session, name: str, version_id: int, selected_at: datetime) -> dict[str, Any]:
    """Record the research selection. This does not validate the strategy or enable execution."""
    select_configuration(session, name, version_id, selected_at)
    stored = load_version(session, version_id)
    if stored is None:
        raise ConfigError("version")
    return {
        "selected": True,
        "version": stored.normalized.version,
        "version_id": stored.version_id,
        "canonical": stored.normalized.canonical,
        "validation_status": "UNVALIDATED",
        "execution_enabled": False,
    }


def evaluation_readiness(session: Session, name: str) -> dict[str, Any]:
    """Report why a saved configuration is not evaluated. This does not start a strategy pass."""
    definition(name)
    stored = load_configuration(session, name)
    selected = selected_configuration(session, name)
    observed = coverage(session)
    reasons: list[str] = []
    if stored is None and selected is None:
        reasons.append("no_saved_configuration")
    if checkpoint(session) is None:
        reasons.append("no_strategy_checkpoint")
    if observed["candle_block"] is None:
        reasons.append("no_analytics_candles")
    if observed["flow_block"] is None:
        reasons.append("no_analytics_flows")
    if observed["whale_block"] is None:
        reasons.append("no_analytics_whales")
    if selected is None:
        reasons.append("worker_reads_empty_configuration")
    else:
        reasons.append("worker_uses_selected_configuration")
    return {
        "name": name,
        "ready": False,
        "reasons": reasons,
        "coverage": {
            "live_block": observed["live_block"],
            "candle_block": observed["candle_block"],
            "flow_block": observed["flow_block"],
            "whale_block": observed["whale_block"],
        },
        "validation_status": "UNVALIDATED",
        "execution_enabled": False,
    }


def parameters_of(body: dict[str, Any]) -> dict[str, Any]:
    if _REJECTED & set(body):
        raise ValueError("rejected")
    parameters = body.get("parameters", {})
    if not isinstance(parameters, dict):
        raise ValueError("parameters")
    return parameters


def _stored(stored) -> dict[str, Any]:
    return {
        "version_id": stored.version_id,
        "version": stored.normalized.version,
        "canonical": stored.normalized.canonical,
        "parameters": _plain(stored.normalized.parameters),
        "hypothesis": stored.hypothesis,
        "origin": stored.origin,
        "validation_status": "UNVALIDATED",
        "execution_enabled": False,
    }


def _field(field) -> dict[str, Any]:
    return {
        "key": field.key,
        "label": field.label,
        "value_type": field.value_type,
        "unit": field.unit,
        "required": field.required,
        "default": _plain(field.default),
        "description": field.description,
        "optimization_eligible": field.optimization_eligible,
    }


def _plain_change(item: dict[str, Any]) -> dict[str, Any]:
    return {"key": item["key"], "left": _plain(item["left"]), "right": _plain(item["right"])}


def _plain(value: Any) -> Any:
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, list):
        return [_plain(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _plain(item) for key, item in value.items()}
    return value
