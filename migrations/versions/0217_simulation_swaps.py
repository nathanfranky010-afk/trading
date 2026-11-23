"""Unevaluated swap reading. The local curve is not executed.

Revision ID: 0217_simulation_swaps
Revises: 0216_simulation_contracts
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import SimulationSwap

revision = "0217_simulation_swaps"
down_revision = "0216_simulation_contracts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    SimulationSwap.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.simulation_swaps TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.simulation_swaps TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.simulation_swaps_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.simulation_swaps")).scalar()
    if rows:
        raise RuntimeError(f"{rows} swap reading rows need revision 0217_simulation_swaps; delete them before downgrading")
    op.drop_table("simulation_swaps", schema="btbs")
