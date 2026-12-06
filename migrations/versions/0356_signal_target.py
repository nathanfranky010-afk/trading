"""Let one regime version store one signal per target. Existing rows stay.

Revision ID: 0356_signal_target
Revises: 0355_rotation_measurements
Create Date: 2026-12-06

target_strategy is null on every signal written before this column. The unique
key treats that null as an empty target, so those rows stay unique. Two targets
at the same version, lifecycle, block, and input version are different rows.
The migration refuses database name btis and any name that does not end with _test.
"""

import sqlalchemy as sa
from alembic import op

from app.database.research_guard import assert_migration_database

revision = "0356_signal_target"
down_revision = "0355_rotation_measurements"
branch_labels = None
depends_on = None


def upgrade() -> None:
    _refuse()
    op.execute(sa.text("ALTER TABLE btss.strategy_signals ADD COLUMN IF NOT EXISTS target_strategy TEXT"))
    op.execute(sa.text("ALTER TABLE btss.strategy_signals DROP CONSTRAINT IF EXISTS uq_strategy_signals_idempotent"))
    op.execute(sa.text("DROP INDEX IF EXISTS btss.uq_strategy_signals_idempotent"))
    op.execute(
        sa.text(
            "CREATE UNIQUE INDEX uq_strategy_signals_idempotent ON btss.strategy_signals "
            "(version_id, lifecycle_id, as_of_block, input_version, COALESCE(target_strategy, ''))"
        )
    )


def downgrade() -> None:
    _refuse()
    bind = op.get_bind()
    duplicates = bind.execute(
        sa.text(
            "SELECT count(*) FROM ("
            "SELECT version_id, lifecycle_id, as_of_block, input_version "
            "FROM btss.strategy_signals "
            "GROUP BY version_id, lifecycle_id, as_of_block, input_version "
            "HAVING count(*) > 1"
            ") AS shared"
        )
    ).scalar()
    if int(duplicates or 0):
        raise RuntimeError("two signals share a block, so the old idempotency key cannot be restored")
    op.execute(sa.text("DROP INDEX IF EXISTS btss.uq_strategy_signals_idempotent"))
    op.execute(sa.text("ALTER TABLE btss.strategy_signals DROP COLUMN IF EXISTS target_strategy"))
    op.execute(
        sa.text(
            "ALTER TABLE btss.strategy_signals ADD CONSTRAINT uq_strategy_signals_idempotent "
            "UNIQUE (version_id, lifecycle_id, as_of_block, input_version)"
        )
    )


def _refuse() -> None:
    name = op.get_bind().execute(sa.text("SELECT current_database()")).scalar()
    assert_migration_database(None if name is None else str(name))
