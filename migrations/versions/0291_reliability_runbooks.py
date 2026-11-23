"""Unauthorized runbook reading. Documents are not an approval.

Revision ID: 0291_reliability_runbooks
Revises: 0290_reliability_incidents
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ReliabilityRunbook

revision = "0291_reliability_runbooks"
down_revision = "0290_reliability_incidents"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ReliabilityRunbook.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.reliability_runbooks TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.reliability_runbooks TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.reliability_runbooks_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.reliability_runbooks")).scalar()
    if rows:
        raise RuntimeError(f"{rows} runbook rows need revision 0291_reliability_runbooks; delete them before downgrading")
    op.drop_table("reliability_runbooks", schema="btbs")
