"""Append-only ranking records, setting audits, and evaluation fingerprints.

Writes refuse a database named btis. execution_enabled stays false.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.database.research_guard import assert_migration_database


def _name(connection: Connection) -> None:
    name = connection.execute(text("SELECT current_database()")).scalar()
    assert_migration_database(None if name is None else str(name))


def insert_ranking(
    connection: Connection,
    *,
    source: str,
    decision: str,
    because: str,
    slot_count: int,
    preregistration_sha256: str,
    chain_settings_version: str | None = None,
    score_revision: str | None = None,
    recorded_at: datetime | None = None,
) -> int:
    _name(connection)
    when = recorded_at or datetime.now(timezone.utc)
    row_id = connection.execute(
        text(
            "INSERT INTO btis.research_ranking_records "
            "(source, decision, because, slot_count, preregistration_sha256, "
            "chain_settings_version, score_revision, recorded_at, execution_enabled) "
            "VALUES (:source, :decision, :because, :slot_count, :checksum, "
            ":chain_settings_version, :score_revision, :recorded_at, FALSE) "
            "RETURNING id"
        ),
        {
            "source": source,
            "decision": decision,
            "because": because,
            "slot_count": slot_count,
            "checksum": preregistration_sha256,
            "chain_settings_version": chain_settings_version,
            "score_revision": score_revision,
            "recorded_at": when,
        },
    ).scalar_one()
    return int(row_id)


def latest_warehouse_ranking(connection: Connection) -> dict | None:
    """The newest warehouse row. A missing table is an unrecorded run."""
    try:
        row = connection.execute(
            text(
                "SELECT id, source, decision, because, slot_count, preregistration_sha256, "
                "chain_settings_version, score_revision, recorded_at "
                "FROM btis.research_ranking_records WHERE source = 'warehouse' "
                "ORDER BY id DESC LIMIT 1"
            )
        ).mappings().first()
    except Exception:
        connection.rollback()
        return None
    return None if row is None else dict(row)


def insert_audit(connection: Connection, audit: dict, *, recorded_at: datetime | None = None) -> int:
    _name(connection)
    when = recorded_at or datetime.now(timezone.utc)
    row_id = connection.execute(
        text(
            "INSERT INTO btis.research_agent_audits "
            "(actor, recorded_at, old_fingerprint, new_fingerprint, evaluation_stale, execution_enabled) "
            "VALUES (:actor, :recorded_at, CAST(:old_fingerprint AS jsonb), CAST(:new_fingerprint AS jsonb), "
            ":evaluation_stale, FALSE) RETURNING id"
        ),
        {
            "actor": audit["actor"],
            "recorded_at": when,
            "old_fingerprint": _json(audit["old_fingerprint"]),
            "new_fingerprint": _json(audit["new_fingerprint"]),
            "evaluation_stale": bool(audit["evaluation_stale"]),
        },
    ).scalar_one()
    return int(row_id)


def insert_evaluation(connection: Connection, fingerprint: dict, *, passed: bool, recorded_at: datetime | None = None) -> int:
    _name(connection)
    when = recorded_at or datetime.now(timezone.utc)
    row_id = connection.execute(
        text(
            "INSERT INTO btis.research_evaluations "
            "(fingerprint, passed, recorded_at, execution_enabled) "
            "VALUES (CAST(:fingerprint AS jsonb), :passed, :recorded_at, FALSE) RETURNING id"
        ),
        {"fingerprint": _json(fingerprint), "passed": passed, "recorded_at": when},
    ).scalar_one()
    return int(row_id)


def latest_evaluation(connection: Connection) -> dict | None:
    try:
        row = connection.execute(
            text(
                "SELECT id, fingerprint, passed, recorded_at FROM btis.research_evaluations "
                "ORDER BY id DESC LIMIT 1"
            )
        ).mappings().first()
    except Exception:
        connection.rollback()
        return None
    return None if row is None else dict(row)


def _json(payload: dict) -> str:
    import json

    return json.dumps(payload, sort_keys=True, separators=(",", ":"))
