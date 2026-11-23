"""Unevaluated quality monitoring. The gap is not a drift statistic.

Revision ID: 0136_qa_drift
Revises: 0135_qa_security
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import QaDrift

revision = "0136_qa_drift"
down_revision = "0135_qa_security"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    QaDrift.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.qa_drift TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.qa_drift TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.qa_drift_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.qa_drift")).scalar()
    if rows:
        raise RuntimeError(f"{rows} quality drift rows need revision 0136; delete them before downgrading")
    op.drop_table("qa_drift", schema="btbs")
