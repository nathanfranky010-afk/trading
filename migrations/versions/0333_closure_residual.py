"""Unauthorized residual risk. The blockers cannot be waived.

Revision ID: 0333_closure_residual
Revises: 0332_closure_ownership
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ClosureResidual

revision = "0333_closure_residual"
down_revision = "0332_closure_ownership"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ClosureResidual.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.closure_residual TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.closure_residual TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.closure_residual_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.closure_residual")).scalar()
    if rows:
        raise RuntimeError(f"{rows} closure_residual rows need revision 0333_closure_residual; delete them before downgrading")
    op.drop_table("closure_residual", schema="btbs")
