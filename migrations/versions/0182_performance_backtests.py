"""Unevaluated backtest performance. No run is started.

Revision ID: 0182_performance_backtests
Revises: 0181_performance_features
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PerformanceBacktest

revision = "0182_performance_backtests"
down_revision = "0181_performance_features"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PerformanceBacktest.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.performance_backtests TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.performance_backtests TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.performance_backtests_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.performance_backtests")).scalar()
    if rows:
        raise RuntimeError(f"{rows} performance backtest rows need revision 0182; delete them before downgrading")
    op.drop_table("performance_backtests", schema="btbs")
