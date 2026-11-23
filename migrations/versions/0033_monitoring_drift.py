"""Drift readings. An insufficient sample does not open a risk decision.

Revision ID: 0033_monitoring_drift
Revises: 0032_monitoring_evaluations
Create Date: 2026-11-22
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import MonitoringDrift

revision = "0033_monitoring_drift"
down_revision = "0032_monitoring_evaluations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    MonitoringDrift.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.monitoring_drift TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.monitoring_drift TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.monitoring_drift_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.monitoring_drift")).scalar()
    if rows:
        raise RuntimeError(f"{rows} monitoring drift rows need revision 0033; delete them before downgrading")
    op.drop_table("monitoring_drift", schema="btbs")
