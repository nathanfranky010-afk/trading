"""Unevaluated capacity. No percentile is stored.

Revision ID: 0287_reliability_capacity
Revises: 0286_reliability_continuity
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ReliabilityCapacity

revision = "0287_reliability_capacity"
down_revision = "0286_reliability_continuity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ReliabilityCapacity.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.reliability_capacity TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.reliability_capacity TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.reliability_capacity_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.reliability_capacity")).scalar()
    if rows:
        raise RuntimeError(f"{rows} capacity rows need revision 0287_reliability_capacity; delete them before downgrading")
    op.drop_table("reliability_capacity", schema="btbs")
