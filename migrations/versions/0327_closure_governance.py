"""Refused governance handover. No agent contract is stored.

Revision ID: 0327_closure_governance
Revises: 0326_closure_risk
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ClosureGovernance

revision = "0327_closure_governance"
down_revision = "0326_closure_risk"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ClosureGovernance.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.closure_governance TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.closure_governance TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.closure_governance_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.closure_governance")).scalar()
    if rows:
        raise RuntimeError(f"{rows} closure_governance rows need revision 0327_closure_governance; delete them before downgrading")
    op.drop_table("closure_governance", schema="btbs")
