"""Unauthorized closure ownership. No owner name is stored.

Revision ID: 0332_closure_ownership
Revises: 0331_closure_runbooks
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ClosureOwnership

revision = "0332_closure_ownership"
down_revision = "0331_closure_runbooks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ClosureOwnership.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.closure_ownership TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.closure_ownership TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.closure_ownership_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.closure_ownership")).scalar()
    if rows:
        raise RuntimeError(f"{rows} closure_ownership rows need revision 0332_closure_ownership; delete them before downgrading")
    op.drop_table("closure_ownership", schema="btbs")
