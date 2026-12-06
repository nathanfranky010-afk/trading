"""Append-only score publications.

Revision ID: 0350_score_publications
Revises: 0349_pool_lifecycle_index
Create Date: 2026-12-06

A published score is a new revision, not an update. The table is not
partitioned. This revision does not rewrite subnet_pool_snapshots or any
other partitioned table. execution_enabled stays false.

The migration refuses database name btis and any name that does not end
with _test. Downgrade drops the trigger, the function, and the table.
"""

import sqlalchemy as sa
from alembic import op

from app.database.research_guard import assert_migration_database

revision = "0350_score_publications"
down_revision = "0349_pool_lifecycle_index"
branch_labels = None
depends_on = None


def upgrade() -> None:
    _refuse_current_database()
    op.execute(
        sa.text(
            "CREATE TABLE IF NOT EXISTS btis.score_publications ("
            "network TEXT NOT NULL, "
            "block_number BIGINT NOT NULL, "
            "block_hash TEXT NOT NULL, "
            "score_version TEXT NOT NULL, "
            "revision INTEGER NOT NULL, "
            "checksum TEXT NOT NULL, "
            "payload TEXT NOT NULL, "
            "watermarks JSONB NOT NULL, "
            "config_version TEXT NOT NULL, "
            "rule_version TEXT NOT NULL, "
            "chain_settings_version TEXT NOT NULL, "
            "dataset_revision TEXT, "
            "published_at TIMESTAMPTZ NOT NULL, "
            "execution_enabled BOOLEAN NOT NULL DEFAULT FALSE, "
            "PRIMARY KEY (network, block_number, block_hash, score_version, revision), "
            "CONSTRAINT score_publication_revision CHECK (revision >= 1), "
            "CONSTRAINT score_publication_execution CHECK (execution_enabled = FALSE))"
        )
    )
    op.execute(
        sa.text(
            "CREATE OR REPLACE FUNCTION btis.reject_score_publication_change() "
            "RETURNS trigger LANGUAGE plpgsql AS $$ "
            "BEGIN "
            "RAISE EXCEPTION 'score_publications are append-only'; "
            "END; "
            "$$"
        )
    )
    op.execute(sa.text("DROP TRIGGER IF EXISTS score_publications_append_only ON btis.score_publications"))
    op.execute(
        sa.text(
            "CREATE TRIGGER score_publications_append_only "
            "BEFORE UPDATE OR DELETE ON btis.score_publications "
            "FOR EACH ROW EXECUTE FUNCTION btis.reject_score_publication_change()"
        )
    )


def downgrade() -> None:
    _refuse_current_database()
    op.execute(sa.text("DROP TRIGGER IF EXISTS score_publications_append_only ON btis.score_publications"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS btis.reject_score_publication_change()"))
    op.execute(sa.text("DROP TABLE IF EXISTS btis.score_publications"))


def _refuse_current_database() -> None:
    name = op.get_bind().execute(sa.text("SELECT current_database()")).scalar()
    assert_migration_database(None if name is None else str(name))
