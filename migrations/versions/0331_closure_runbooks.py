"""Unauthorized closure runbooks. Existing documents are not an approval.

Revision ID: 0331_closure_runbooks
Revises: 0330_closure_release
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ClosureRunbook

revision = "0331_closure_runbooks"
down_revision = "0330_closure_release"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ClosureRunbook.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.closure_runbooks TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.closure_runbooks TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.closure_runbooks_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.closure_runbooks")).scalar()
    if rows:
        raise RuntimeError(f"{rows} closure_runbooks rows need revision 0331_closure_runbooks; delete them before downgrading")
    op.drop_table("closure_runbooks", schema="btbs")
