"""Lifecycle events. A suspended strategy opens no paper position.

Revision ID: 0036_monitoring_lifecycles
Revises: 0035_monitoring_actions
Create Date: 2026-11-22
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import MonitoringLifecycle

revision = "0036_monitoring_lifecycles"
down_revision = "0035_monitoring_actions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    MonitoringLifecycle.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.monitoring_lifecycles TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.monitoring_lifecycles TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.monitoring_lifecycles_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.monitoring_lifecycles")).scalar()
    if rows:
        raise RuntimeError(f"{rows} monitoring lifecycles need revision 0036; delete them before downgrading")
    op.drop_table("monitoring_lifecycles", schema="btbs")
