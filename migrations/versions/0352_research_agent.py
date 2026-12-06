"""Research ranking records and agent audit. execution_enabled stays false.

Revision ID: 0352_research_agent
Revises: 0351_retire_mission_recorders
Create Date: 2026-12-06

The migration refuses database name btis and any name that does not end with _test.
"""

import sqlalchemy as sa
from alembic import op

from app.database.research_guard import assert_migration_database

revision = "0352_research_agent"
down_revision = "0351_retire_mission_recorders"
branch_labels = None
depends_on = None


def upgrade() -> None:
    _refuse()
    op.execute(
        sa.text(
            "CREATE TABLE IF NOT EXISTS btis.research_ranking_records ("
            "id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY, "
            "source TEXT NOT NULL, "
            "decision TEXT NOT NULL, "
            "because TEXT NOT NULL, "
            "slot_count INTEGER NOT NULL, "
            "preregistration_sha256 TEXT NOT NULL, "
            "chain_settings_version TEXT, "
            "score_revision TEXT, "
            "recorded_at TIMESTAMPTZ NOT NULL, "
            "execution_enabled BOOLEAN NOT NULL DEFAULT FALSE, "
            "CONSTRAINT research_ranking_source CHECK (source IN ('warehouse', 'fixture')), "
            "CONSTRAINT research_ranking_decision CHECK (decision IN ('PASS', 'FAIL', 'INSUFFICIENT')), "
            "CONSTRAINT research_ranking_execution CHECK (execution_enabled = FALSE))"
        )
    )
    op.execute(
        sa.text(
            "CREATE TABLE IF NOT EXISTS btis.research_agent_audits ("
            "id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY, "
            "actor TEXT NOT NULL, "
            "recorded_at TIMESTAMPTZ NOT NULL, "
            "old_fingerprint JSONB NOT NULL, "
            "new_fingerprint JSONB NOT NULL, "
            "evaluation_stale BOOLEAN NOT NULL, "
            "execution_enabled BOOLEAN NOT NULL DEFAULT FALSE, "
            "CONSTRAINT research_audit_execution CHECK (execution_enabled = FALSE))"
        )
    )
    op.execute(
        sa.text(
            "CREATE TABLE IF NOT EXISTS btis.research_evaluations ("
            "id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY, "
            "fingerprint JSONB NOT NULL, "
            "passed BOOLEAN NOT NULL, "
            "recorded_at TIMESTAMPTZ NOT NULL, "
            "execution_enabled BOOLEAN NOT NULL DEFAULT FALSE, "
            "CONSTRAINT research_evaluation_execution CHECK (execution_enabled = FALSE))"
        )
    )


def downgrade() -> None:
    _refuse()
    op.execute(sa.text("DROP TABLE IF EXISTS btis.research_evaluations"))
    op.execute(sa.text("DROP TABLE IF EXISTS btis.research_agent_audits"))
    op.execute(sa.text("DROP TABLE IF EXISTS btis.research_ranking_records"))


def _refuse() -> None:
    name = op.get_bind().execute(sa.text("SELECT current_database()")).scalar()
    assert_migration_database(None if name is None else str(name))
