"""Opt-in paper capital policies, decision evidence and mark units. No history rewrite."""

from alembic import op
import sqlalchemy as sa

from app.database.research_guard import assert_migration_database

revision = "0360_paper_capital"
down_revision = "0359_paper_equity_marks"
branch_labels = None
depends_on = None

_COLUMNS = (
    ("btps.paper_workers", "capital_policy", "JSONB"),
    ("btps.paper_replay_runs", "capital_policy", "JSONB"),
    ("btrs.risk_policies", "capital_policy", "JSONB"),
    ("btrs.risk_decisions", "capital_inputs", "JSONB"),
    ("btps.paper_snapshots", "valuation_method", "TEXT"),
)


def upgrade() -> None:
    bind = op.get_bind()
    assert_migration_database(bind.scalar(sa.text("SELECT current_database()")))
    for table, column, kind in _COLUMNS:
        # The early bootstrap revisions use the installed ORM on a fresh database.
        op.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {column} {kind}")
    op.execute("CREATE INDEX IF NOT EXISTS ix_paper_orders_account_signal ON btps.paper_orders (account_id, signal_id)")


def downgrade() -> None:
    bind = op.get_bind()
    assert_migration_database(bind.scalar(sa.text("SELECT current_database()")))
    for table, column, _ in _COLUMNS:
        if bind.scalar(sa.text(f"SELECT EXISTS (SELECT 1 FROM {table} WHERE {column} IS NOT NULL)")):
            raise RuntimeError("stored paper capital policy or valuation history requires revision 0360")
    op.execute("DROP INDEX IF EXISTS btps.ix_paper_orders_account_signal")
    for table, column, _ in reversed(_COLUMNS):
        op.execute(f"ALTER TABLE {table} DROP COLUMN {column}")
