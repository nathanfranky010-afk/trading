"""Unevaluated risk and paper performance. Latency stays empty.

Revision ID: 0184_performance_decisions
Revises: 0183_performance_schedules
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PerformanceDecision

revision = "0184_performance_decisions"
down_revision = "0183_performance_schedules"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PerformanceDecision.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.performance_decisions TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.performance_decisions TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.performance_decisions_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.performance_decisions")).scalar()
    if rows:
        raise RuntimeError(f"{rows} performance decision rows need revision 0184; delete them before downgrading")
    op.drop_table("performance_decisions", schema="btbs")
