"""Unverified reconciliation. No second source is stored.

Revision ID: 0208_data_reconciliations
Revises: 0207_data_temporal_checks
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import DataReconciliation

revision = "0208_data_reconciliations"
down_revision = "0207_data_temporal_checks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    DataReconciliation.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.data_reconciliations TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.data_reconciliations TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.data_reconciliations_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.data_reconciliations")).scalar()
    if rows:
        raise RuntimeError(f"{rows} reconciliation rows need revision 0208_data_reconciliations; delete them before downgrading")
    op.drop_table("data_reconciliations", schema="btbs")
