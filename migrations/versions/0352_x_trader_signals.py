"""Outside-signal log. Labels stay in config. execution_enabled stays false.

Revision ID: 0352_x_trader_signals
Revises: 0351_retire_mission_recorders
Create Date: 2026-12-06

This revision and 0352_research_agent can both sit on 0351 until one merges.
Apply both with `alembic upgrade heads` while the two heads exist. After the
other revision is on main, point this file's down_revision at it.

The migration refuses database name btis and any name that does not end with
_test. Downgrade drops the table. The table does not change a score.
"""

import sqlalchemy as sa
from alembic import op

from app.database.research_guard import assert_migration_database

revision = "0352_x_trader_signals"
down_revision = "0351_retire_mission_recorders"
branch_labels = None
depends_on = None


def upgrade() -> None:
    _refuse_current_database()
    op.execute(
        sa.text(
            "CREATE TABLE IF NOT EXISTS btis.outside_signals ("
            "signal_id BIGSERIAL PRIMARY KEY, "
            "source_handle TEXT NOT NULL, "
            "claim TEXT NOT NULL, "
            "asset TEXT NOT NULL, "
            "direction TEXT NOT NULL, "
            "horizon_blocks INTEGER NOT NULL, "
            "as_of TIMESTAMPTZ NOT NULL, "
            "later_return_rao BIGINT, "
            "outcome TEXT, "
            "excluded BOOLEAN NOT NULL DEFAULT FALSE, "
            "execution_enabled BOOLEAN NOT NULL DEFAULT FALSE, "
            "created_at TIMESTAMPTZ NOT NULL DEFAULT now(), "
            "CONSTRAINT outside_signal_direction CHECK (direction IN ('up', 'down', 'flat')), "
            "CONSTRAINT outside_signal_horizon CHECK (horizon_blocks > 0), "
            "CONSTRAINT outside_signal_outcome CHECK (outcome IS NULL OR outcome IN ('hit', 'miss')), "
            "CONSTRAINT outside_signal_execution CHECK (execution_enabled = FALSE))"
        )
    )


def downgrade() -> None:
    _refuse_current_database()
    op.execute(sa.text("DROP TABLE IF EXISTS btis.outside_signals"))


def _refuse_current_database() -> None:
    bind = op.get_bind()
    name = bind.execute(sa.text("SELECT current_database()")).scalar()
    assert_migration_database(None if name is None else str(name))
