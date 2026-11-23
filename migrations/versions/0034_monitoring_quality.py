"""Point-in-time data quality. A missing regime is not stored as a market label.

Revision ID: 0034_monitoring_quality
Revises: 0033_monitoring_drift
Create Date: 2026-11-22
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import MonitoringQuality

revision = "0034_monitoring_quality"
down_revision = "0033_monitoring_drift"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    MonitoringQuality.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.monitoring_quality TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.monitoring_quality TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.monitoring_quality_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.monitoring_quality")).scalar()
    if rows:
        raise RuntimeError(f"{rows} monitoring quality rows need revision 0034; delete them before downgrading")
    op.drop_table("monitoring_quality", schema="btbs")
