"""Unknown regression detection. A missing baseline stays unknown.

Revision ID: 0187_performance_regressions
Revises: 0186_performance_costs
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PerformanceRegression

revision = "0187_performance_regressions"
down_revision = "0186_performance_costs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PerformanceRegression.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.performance_regressions TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.performance_regressions TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.performance_regressions_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.performance_regressions")).scalar()
    if rows:
        raise RuntimeError(f"{rows} performance regression rows need revision 0187; delete them before downgrading")
    op.drop_table("performance_regressions", schema="btbs")
