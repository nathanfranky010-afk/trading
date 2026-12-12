"""Retain the pre-order mark as well as the closing paper equity mark."""

import sqlalchemy as sa
from alembic import op

from app.database.research_guard import assert_migration_database

revision = "0359_paper_equity_marks"
down_revision = "0358_risk_paper_account"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    assert_migration_database(bind.scalar(sa.text("SELECT current_database()")))
    # Earlier migrations create the tables from the current ORM on fresh databases.
    op.execute(
        "ALTER TABLE btps.paper_snapshots ADD COLUMN IF NOT EXISTS equity_before_tao_rao NUMERIC(78,0) "
        "CONSTRAINT ck_paper_snapshots_equity_before_tao_rao_nonneg CHECK (equity_before_tao_rao >= 0)"
    )
    op.execute(
        "CREATE INDEX ix_paper_snapshots_account_mark ON btps.paper_snapshots "
        "(account_id, (GREATEST(equity_before_tao_rao, equity_tao_rao)))"
    )


def downgrade() -> None:
    bind = op.get_bind()
    assert_migration_database(bind.scalar(sa.text("SELECT current_database()")))
    if bind.scalar(sa.text("SELECT EXISTS (SELECT 1 FROM btps.paper_snapshots WHERE equity_before_tao_rao IS NOT NULL)")):
        raise RuntimeError("stored pre-order equity marks require revision 0359")
    op.drop_column("paper_snapshots", "equity_before_tao_rao", schema="btps")
