"""Unevaluated reliability handover. Recovery objectives stay empty.

Revision ID: 0329_closure_reliability
Revises: 0328_closure_security
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ClosureReliability

revision = "0329_closure_reliability"
down_revision = "0328_closure_security"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ClosureReliability.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.closure_reliability TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.closure_reliability TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.closure_reliability_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.closure_reliability")).scalar()
    if rows:
        raise RuntimeError(f"{rows} closure_reliability rows need revision 0329_closure_reliability; delete them before downgrading")
    op.drop_table("closure_reliability", schema="btbs")
