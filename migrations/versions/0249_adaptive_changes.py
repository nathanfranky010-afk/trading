"""Insufficient change reading. No change point is invented.

Revision ID: 0249_adaptive_changes
Revises: 0248_adaptive_attribution
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AdaptiveChange

revision = "0249_adaptive_changes"
down_revision = "0248_adaptive_attribution"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AdaptiveChange.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.adaptive_changes TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.adaptive_changes TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.adaptive_changes_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.adaptive_changes")).scalar()
    if rows:
        raise RuntimeError(f"{rows} change rows need revision 0249_adaptive_changes; delete them before downgrading")
    op.drop_table("adaptive_changes", schema="btbs")
