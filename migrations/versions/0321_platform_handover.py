"""Unrun platform handover. No rehearsal was executed.

Revision ID: 0321_platform_handover
Revises: 0320_platform_evidence
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PlatformHandover

revision = "0321_platform_handover"
down_revision = "0320_platform_evidence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PlatformHandover.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.platform_handover TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.platform_handover TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.platform_handover_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.platform_handover")).scalar()
    if rows:
        raise RuntimeError(f"{rows} platform_handover rows need revision 0321_platform_handover; delete them before downgrading")
    op.drop_table("platform_handover", schema="btbs")
