"""Keep the paper account that supplied a risk decision's cash and holdings."""

import sqlalchemy as sa
from alembic import op

from app.database.research_guard import assert_migration_database

revision = "0358_risk_paper_account"
down_revision = "0357_regime_map_note"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    assert_migration_database(bind.scalar(sa.text("SELECT current_database()")))
    # Historical decisions can belong to more than one order/account. Do not
    # assign them a single owner or rewrite the keys used by posted ledger legs.
    op.execute("ALTER TABLE btrs.risk_decisions ADD COLUMN IF NOT EXISTS paper_account_id BIGINT")
    op.create_foreign_key(
        "fk_risk_decisions_paper_account", "risk_decisions", "paper_accounts",
        ["paper_account_id"], ["id"], source_schema="btrs", referent_schema="btps", ondelete="RESTRICT",
    )


def downgrade() -> None:
    bind = op.get_bind()
    assert_migration_database(bind.scalar(sa.text("SELECT current_database()")))
    if bind.scalar(sa.text("SELECT EXISTS (SELECT 1 FROM btrs.risk_decisions WHERE paper_account_id IS NOT NULL)")):
        raise RuntimeError("account-scoped paper decisions require revision 0358")
    op.drop_column("risk_decisions", "paper_account_id", schema="btrs")
