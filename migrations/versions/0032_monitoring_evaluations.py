"""Paper-ledger evaluations. An empty journal stores no return.

Revision ID: 0032_monitoring_evaluations
Revises: 0031_monitoring_baselines
Create Date: 2026-11-22
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import MonitoringEvaluation

revision = "0032_monitoring_evaluations"
down_revision = "0031_monitoring_baselines"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    MonitoringEvaluation.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.monitoring_evaluations TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.monitoring_evaluations TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.monitoring_evaluations_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.monitoring_evaluations")).scalar()
    if rows:
        raise RuntimeError(f"{rows} monitoring evaluations need revision 0032; delete them before downgrading")
    op.drop_table("monitoring_evaluations", schema="btbs")
