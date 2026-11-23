"""A monitoring response through BTRS. Caps stay unset, so exposure is not increased.

Revision ID: 0035_monitoring_actions
Revises: 0034_monitoring_quality
Create Date: 2026-11-22
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import MonitoringAction

revision = "0035_monitoring_actions"
down_revision = "0034_monitoring_quality"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    MonitoringAction.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.monitoring_actions TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.monitoring_actions TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.monitoring_actions_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.monitoring_actions")).scalar()
    if rows:
        raise RuntimeError(f"{rows} monitoring actions need revision 0035; delete them before downgrading")
    op.drop_table("monitoring_actions", schema="btbs")
