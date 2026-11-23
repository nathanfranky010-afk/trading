"""Unevaluated backtest reading. Stored runs are not a certificate.

Revision ID: 0222_simulation_backtests
Revises: 0221_simulation_replays
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import SimulationBacktest

revision = "0222_simulation_backtests"
down_revision = "0221_simulation_replays"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    SimulationBacktest.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.simulation_backtests TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.simulation_backtests TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.simulation_backtests_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.simulation_backtests")).scalar()
    if rows:
        raise RuntimeError(f"{rows} backtest reading rows need revision 0222_simulation_backtests; delete them before downgrading")
    op.drop_table("simulation_backtests", schema="btbs")
