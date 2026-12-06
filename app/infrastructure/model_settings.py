"""Persist a non-secret model change and its audit row. The key stays in btis.env."""

from __future__ import annotations

from pathlib import Path

import yaml

from app.application.model_client import apply_model_change
from app.application.research_store import insert_audit
from app.config.settings import ResearchAgentSettings


def write_override(path: Path, settings: ResearchAgentSettings) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = settings.model_dump()
    path.write_text(yaml.safe_dump(payload, sort_keys=True), encoding="utf-8")


def commit_change(
    settings: ResearchAgentSettings,
    changes: dict,
    *,
    actor: str,
    at: str,
    is_admin: bool,
    override_path: Path | None,
    connection=None,
) -> dict:
    """A viewer is refused. An admin write appends an audit row and marks evaluation when the identity changes."""
    if not is_admin:
        return {"saved": False, "reason": "viewer", "execution_enabled": False}
    updated, audit = apply_model_change(settings, changes, actor=actor, at=at)
    if override_path is not None:
        write_override(override_path, updated)
    if connection is not None:
        audit["id"] = insert_audit(connection, audit)
    return {"saved": True, "reason": None, "settings": updated, "audit": audit, "execution_enabled": False}
