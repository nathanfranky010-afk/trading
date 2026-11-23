"""Failed closure reconciliation. No committed release decision is stored.

Revision ID: 0323_closure_reconciliation
Revises: 0322_platform_decision
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ClosureReconciliation

revision = "0323_closure_reconciliation"
down_revision = "0322_platform_decision"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ClosureReconciliation.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.closure_reconciliation TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.closure_reconciliation TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.closure_reconciliation_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.closure_reconciliation")).scalar()
    if rows:
        raise RuntimeError(f"{rows} closure_reconciliation rows need revision 0323_closure_reconciliation; delete them before downgrading")
    op.drop_table("closure_reconciliation", schema="btbs")
