"""Unauthorized restriction. No strategy is suspended.

Revision ID: 0250_adaptive_restrictions
Revises: 0249_adaptive_changes
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AdaptiveRestriction

revision = "0250_adaptive_restrictions"
down_revision = "0249_adaptive_changes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AdaptiveRestriction.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.adaptive_restrictions TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.adaptive_restrictions TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.adaptive_restrictions_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.adaptive_restrictions")).scalar()
    if rows:
        raise RuntimeError(f"{rows} restriction rows need revision 0250_adaptive_restrictions; delete them before downgrading")
    op.drop_table("adaptive_restrictions", schema="btbs")
