"""Preserve the timing evidence of new paper fills; legacy rows remain untouched."""

from alembic import op
import sqlalchemy as sa

from app.database.research_guard import assert_migration_database

revision = "0361_paper_execution_clock"
down_revision = "0360_paper_capital"
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    assert_migration_database(connection.scalar(sa.text("SELECT current_database()")))
    op.execute("ALTER TABLE btps.paper_fills ADD COLUMN IF NOT EXISTS execution_evidence JSONB")
    op.execute("CREATE INDEX IF NOT EXISTS ix_signal_history_activation "
               "ON btss.signal_history (signal_id, effective_at) WHERE state = 'ACTIVE'")


def downgrade() -> None:
    connection = op.get_bind()
    assert_migration_database(connection.scalar(sa.text("SELECT current_database()")))
    if connection.scalar(sa.text("SELECT EXISTS (SELECT 1 FROM btps.paper_fills WHERE execution_evidence IS NOT NULL)")):
        raise RuntimeError("cannot discard recorded paper execution evidence")
    op.execute("DROP INDEX IF EXISTS btss.ix_signal_history_activation")
    op.execute("ALTER TABLE btps.paper_fills DROP COLUMN execution_evidence")
