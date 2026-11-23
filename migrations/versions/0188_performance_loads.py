"""Unrun load testing. A clear scan is not a load test.

Revision ID: 0188_performance_loads
Revises: 0187_performance_regressions
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PerformanceLoad

revision = "0188_performance_loads"
down_revision = "0187_performance_regressions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PerformanceLoad.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.performance_loads TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.performance_loads TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.performance_loads_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.performance_loads")).scalar()
    if rows:
        raise RuntimeError(f"{rows} performance load rows need revision 0188; delete them before downgrading")
    op.drop_table("performance_loads", schema="btbs")
