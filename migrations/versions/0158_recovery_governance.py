"""Unauthorized governance recovery. Revoked authority stays revoked.

Revision ID: 0158_recovery_governance
Revises: 0157_recovery_ledgers
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import RecoveryGovernance

revision = "0158_recovery_governance"
down_revision = "0157_recovery_ledgers"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    RecoveryGovernance.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.recovery_governance TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.recovery_governance TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.recovery_governance_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.recovery_governance")).scalar()
    if rows:
        raise RuntimeError(f"{rows} recovery governance rows need revision 0158; delete them before downgrading")
    op.drop_table("recovery_governance", schema="btbs")
