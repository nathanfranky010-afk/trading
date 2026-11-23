"""Unevaluated capacity. Forecast bands stay empty.

Revision ID: 0185_performance_forecasts
Revises: 0184_performance_decisions
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PerformanceForecast

revision = "0185_performance_forecasts"
down_revision = "0184_performance_decisions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PerformanceForecast.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.performance_forecasts TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.performance_forecasts TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.performance_forecasts_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.performance_forecasts")).scalar()
    if rows:
        raise RuntimeError(f"{rows} performance forecast rows need revision 0185; delete them before downgrading")
    op.drop_table("performance_forecasts", schema="btbs")
