"""Unrun closure rehearsal. No drill was executed.

Revision ID: 0334_closure_rehearsal
Revises: 0333_closure_residual
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ClosureRehearsal

revision = "0334_closure_rehearsal"
down_revision = "0333_closure_residual"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ClosureRehearsal.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.closure_rehearsal TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.closure_rehearsal TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.closure_rehearsal_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.closure_rehearsal")).scalar()
    if rows:
        raise RuntimeError(f"{rows} closure_rehearsal rows need revision 0334_closure_rehearsal; delete them before downgrading")
    op.drop_table("closure_rehearsal", schema="btbs")
