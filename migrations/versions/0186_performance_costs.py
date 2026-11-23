"""Unverified cost. No infrastructure price is stored.

Revision ID: 0186_performance_costs
Revises: 0185_performance_forecasts
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PerformanceCost

revision = "0186_performance_costs"
down_revision = "0185_performance_forecasts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PerformanceCost.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.performance_costs TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.performance_costs TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.performance_costs_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.performance_costs")).scalar()
    if rows:
        raise RuntimeError(f"{rows} performance cost rows need revision 0186; delete them before downgrading")
    op.drop_table("performance_costs", schema="btbs")
