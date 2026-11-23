"""Immutable monitoring baselines. Upstream research rows are unchanged.

Revision ID: 0031_monitoring_baselines
Revises: 0030_experiment_attributions
Create Date: 2026-11-22
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import MonitoringBaseline

revision = "0031_monitoring_baselines"
down_revision = "0030_experiment_attributions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    MonitoringBaseline.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.monitoring_baselines TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.monitoring_baselines TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.monitoring_baselines_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.monitoring_baselines")).scalar()
    if rows:
        raise RuntimeError(f"{rows} monitoring baselines need revision 0031; delete them before downgrading")
    op.drop_table("monitoring_baselines", schema="btbs")
