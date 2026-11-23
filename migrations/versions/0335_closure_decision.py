"""Closure decision. This version does not close the project.

Revision ID: 0335_closure_decision
Revises: 0334_closure_rehearsal
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ClosureDecision

revision = "0335_closure_decision"
down_revision = "0334_closure_rehearsal"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ClosureDecision.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.closure_decisions TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.closure_decisions TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.closure_decisions_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.closure_decisions")).scalar()
    if rows:
        raise RuntimeError(f"{rows} closure_decisions rows need revision 0335_closure_decision; delete them before downgrading")
    op.drop_table("closure_decisions", schema="btbs")
