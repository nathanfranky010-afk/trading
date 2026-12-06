"""Store block-pinned rotation inputs. execution_enabled stays false.

Revision ID: 0355_rotation_measurements
Revises: 0354_outside_signal_posts
Create Date: 2026-12-06

One row per lifecycle, block, and model version. A missing cost stays NULL.
The migration refuses database name btis and any name that does not end with _test.
"""

import sqlalchemy as sa
from alembic import op

from app.database.research_guard import assert_migration_database

revision = "0355_rotation_measurements"
down_revision = "0354_outside_signal_posts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    _refuse()
    op.execute(
        sa.text(
            "CREATE TABLE IF NOT EXISTS btis.rotation_measurements ("
            "lifecycle_id BIGINT NOT NULL, "
            "as_of_block BIGINT NOT NULL, "
            "model_version TEXT NOT NULL, "
            "entry_cost_rao NUMERIC(78, 0), "
            "exit_cost_rao NUMERIC(78, 0), "
            "advantage_rao NUMERIC(78, 0), "
            "risk_penalty NUMERIC(38, 18), "
            "PRIMARY KEY (lifecycle_id, as_of_block, model_version), "
            "CONSTRAINT fk_rotation_measurements_lifecycle "
            "FOREIGN KEY (lifecycle_id) REFERENCES btis.subnet_lifecycles (id) ON DELETE RESTRICT, "
            "CONSTRAINT ck_rotation_measurements_entry_cost_rao_nonneg "
            "CHECK (entry_cost_rao IS NULL OR entry_cost_rao >= 0), "
            "CONSTRAINT ck_rotation_measurements_exit_cost_rao_nonneg "
            "CHECK (exit_cost_rao IS NULL OR exit_cost_rao >= 0), "
            "CONSTRAINT ck_rotation_measurements_advantage_rao_nonneg "
            "CHECK (advantage_rao IS NULL OR advantage_rao >= 0), "
            "CONSTRAINT ck_rotation_measurements_risk_penalty_nonneg "
            "CHECK (risk_penalty IS NULL OR risk_penalty >= 0))"
        )
    )


def downgrade() -> None:
    _refuse()
    op.execute(sa.text("DROP TABLE IF EXISTS btis.rotation_measurements"))


def _refuse() -> None:
    name = op.get_bind().execute(sa.text("SELECT current_database()")).scalar()
    assert_migration_database(None if name is None else str(name))
