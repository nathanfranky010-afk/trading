"""Failed quality governance. Certification does not authorize live trading.

Revision ID: 0140_qa_governance
Revises: 0139_qa_incidents
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import QaGovernance

revision = "0140_qa_governance"
down_revision = "0139_qa_incidents"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    QaGovernance.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.qa_governance TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.qa_governance TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.qa_governance_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.qa_governance")).scalar()
    if rows:
        raise RuntimeError(f"{rows} quality governance rows need revision 0140; delete them before downgrading")
    op.drop_table("qa_governance", schema="btbs")
