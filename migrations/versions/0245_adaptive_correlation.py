"""Unevaluated correlation reading. No series is estimated.

Revision ID: 0245_adaptive_correlation
Revises: 0244_adaptive_allocation
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AdaptiveCorrelation

revision = "0245_adaptive_correlation"
down_revision = "0244_adaptive_allocation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AdaptiveCorrelation.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.adaptive_correlation TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.adaptive_correlation TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.adaptive_correlation_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.adaptive_correlation")).scalar()
    if rows:
        raise RuntimeError(f"{rows} correlation drift rows need revision 0245_adaptive_correlation; delete them before downgrading")
    op.drop_table("adaptive_correlation", schema="btbs")
