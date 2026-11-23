"""Unevaluated ledger recovery. No balance is adjusted.

Revision ID: 0157_recovery_ledgers
Revises: 0156_recovery_research
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import RecoveryLedger

revision = "0157_recovery_ledgers"
down_revision = "0156_recovery_research"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    RecoveryLedger.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.recovery_ledgers TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.recovery_ledgers TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.recovery_ledgers_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.recovery_ledgers")).scalar()
    if rows:
        raise RuntimeError(f"{rows} recovery ledgers need revision 0157; delete them before downgrading")
    op.drop_table("recovery_ledgers", schema="btbs")
