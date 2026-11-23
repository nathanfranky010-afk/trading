"""Unauthorized scheduling. No worker is started.

Revision ID: 0183_performance_schedules
Revises: 0182_performance_backtests
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PerformanceSchedule

revision = "0183_performance_schedules"
down_revision = "0182_performance_backtests"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PerformanceSchedule.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.performance_schedules TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.performance_schedules TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.performance_schedules_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.performance_schedules")).scalar()
    if rows:
        raise RuntimeError(f"{rows} performance schedule rows need revision 0183; delete them before downgrading")
    op.drop_table("performance_schedules", schema="btbs")
