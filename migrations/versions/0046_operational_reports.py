"""One stored operational report. Delivery is not claimed.

Revision ID: 0046_operational_reports
Revises: 0045_reliability_readings
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import OperationalReport

revision = "0046_operational_reports"
down_revision = "0045_reliability_readings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    OperationalReport.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.operational_reports TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.operational_reports TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.operational_reports_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.operational_reports")).scalar()
    if rows:
        raise RuntimeError(f"{rows} operational reports need revision 0046; delete them before downgrading")
    op.drop_table("operational_reports", schema="btbs")
