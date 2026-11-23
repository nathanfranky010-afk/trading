"""An unrun drill. No fault is injected.

Revision ID: 0161_recovery_drills
Revises: 0160_recovery_verifications
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import RecoveryDrill

revision = "0161_recovery_drills"
down_revision = "0160_recovery_verifications"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    RecoveryDrill.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.recovery_drills TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.recovery_drills TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.recovery_drills_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.recovery_drills")).scalar()
    if rows:
        raise RuntimeError(f"{rows} recovery drills need revision 0161; delete them before downgrading")
    op.drop_table("recovery_drills", schema="btbs")
