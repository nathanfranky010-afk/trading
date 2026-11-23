"""Unauthorized closure release. The release is not frozen.

Revision ID: 0330_closure_release
Revises: 0329_closure_reliability
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ClosureRelease

revision = "0330_closure_release"
down_revision = "0329_closure_reliability"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ClosureRelease.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.closure_release TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.closure_release TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.closure_release_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.closure_release")).scalar()
    if rows:
        raise RuntimeError(f"{rows} closure_release rows need revision 0330_closure_release; delete them before downgrading")
    op.drop_table("closure_release", schema="btbs")
