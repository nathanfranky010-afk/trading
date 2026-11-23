"""Unauthorized continuity. No service is resumed.

Revision ID: 0162_recovery_continuity
Revises: 0161_recovery_drills
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import RecoveryContinuity

revision = "0162_recovery_continuity"
down_revision = "0161_recovery_drills"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    RecoveryContinuity.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.recovery_continuity TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.recovery_continuity TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.recovery_continuity_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.recovery_continuity")).scalar()
    if rows:
        raise RuntimeError(f"{rows} recovery continuity rows need revision 0162; delete them before downgrading")
    op.drop_table("recovery_continuity", schema="btbs")
