"""Drop exclusive Mission 21, 24, and 25 recorder tables.

Revision ID: 0351_retire_mission_recorders
Revises: 0350_score_publications
Create Date: 2026-12-06

Shared tables stay. CollectionJob 109 is not changed. A database named btis
is refused, and so is any name that does not end with _test. Downgrade
recreates the empty exclusive tables. execution_enabled is unchanged.

If a table still has rows, set BTIS_MISSION_ARCHIVE_MANIFEST to the export
manifest and the checksums must match. An empty table is recorded as skipped.
"""

import hashlib
import json
import os
from pathlib import Path

import sqlalchemy as sa
from alembic import op

from app.backtesting.mission_retirement import EXCLUSIVE_TABLES, exclusive_models
from app.database.research_guard import assert_migration_database

revision = "0351_retire_mission_recorders"
down_revision = "0350_score_publications"
branch_labels = None
depends_on = None


def upgrade() -> None:
    _refuse_current_database()
    bind = op.get_bind()
    manifest = os.environ.get("BTIS_MISSION_ARCHIVE_MANIFEST", "").strip()
    for table in EXCLUSIVE_TABLES:
        count = bind.execute(sa.text(f"SELECT count(*) FROM btbs.{table}")).scalar()
        if count:
            _require_manifest(manifest, table, int(count))
    for model in exclusive_models():
        model.__table__.drop(bind, checkfirst=False)


def downgrade() -> None:
    _refuse_current_database()
    bind = op.get_bind()
    for model in exclusive_models():
        model.__table__.create(bind, checkfirst=True)


def _require_manifest(path: str, table: str, count: int) -> None:
    if not path:
        raise RuntimeError(
            f"btbs.{table} has {count} rows. Export them and set BTIS_MISSION_ARCHIVE_MANIFEST before dropping."
        )
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    entry = payload["tables"][table]
    if entry.get("skipped"):
        raise RuntimeError(f"btbs.{table} is not empty, but the manifest skipped it")
    file_path = Path(path).parent / str(entry["file"])
    digest = hashlib.sha256(file_path.read_bytes()).hexdigest()
    if digest != entry["sha256"] or int(entry["rows"]) != count:
        raise RuntimeError(f"archive checksum does not match btbs.{table}")


def _refuse_current_database() -> None:
    name = op.get_bind().execute(sa.text("SELECT current_database()")).scalar()
    assert_migration_database(None if name is None else str(name))
