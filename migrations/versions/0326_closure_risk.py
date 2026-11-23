"""Failed risk handover. The account path stays open.

Revision ID: 0326_closure_risk
Revises: 0325_closure_research
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ClosureRisk

revision = "0326_closure_risk"
down_revision = "0325_closure_research"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ClosureRisk.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.closure_risk TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.closure_risk TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.closure_risk_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.closure_risk")).scalar()
    if rows:
        raise RuntimeError(f"{rows} closure_risk rows need revision 0326_closure_risk; delete them before downgrading")
    op.drop_table("closure_risk", schema="btbs")
