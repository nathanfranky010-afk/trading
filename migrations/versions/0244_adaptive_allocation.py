"""Insufficient allocation reading. No weight is stored.

Revision ID: 0244_adaptive_allocation
Revises: 0243_adaptive_degradation
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AdaptiveAllocation

revision = "0244_adaptive_allocation"
down_revision = "0243_adaptive_degradation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AdaptiveAllocation.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.adaptive_allocation TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.adaptive_allocation TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.adaptive_allocation_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.adaptive_allocation")).scalar()
    if rows:
        raise RuntimeError(f"{rows} allocation drift rows need revision 0244_adaptive_allocation; delete them before downgrading")
    op.drop_table("adaptive_allocation", schema="btbs")
