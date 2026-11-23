"""Unauthorized reallocation. No weight is written.

Revision ID: 0251_adaptive_reallocations
Revises: 0250_adaptive_restrictions
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AdaptiveReallocation

revision = "0251_adaptive_reallocations"
down_revision = "0250_adaptive_restrictions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AdaptiveReallocation.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.adaptive_reallocations TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.adaptive_reallocations TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.adaptive_reallocations_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.adaptive_reallocations")).scalar()
    if rows:
        raise RuntimeError(f"{rows} reallocation rows need revision 0251_adaptive_reallocations; delete them before downgrading")
    op.drop_table("adaptive_reallocations", schema="btbs")
