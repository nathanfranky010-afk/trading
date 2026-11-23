"""Insufficient paper continuity. No action is authorized.

Revision ID: 0286_reliability_continuity
Revises: 0285_reliability_workers
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ReliabilityContinuity

revision = "0286_reliability_continuity"
down_revision = "0285_reliability_workers"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ReliabilityContinuity.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.reliability_continuity TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.reliability_continuity TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.reliability_continuity_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.reliability_continuity")).scalar()
    if rows:
        raise RuntimeError(f"{rows} continuity rows need revision 0286_reliability_continuity; delete them before downgrading")
    op.drop_table("reliability_continuity", schema="btbs")
