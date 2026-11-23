"""Unauthorized capacity reading. Risk is not overridden.

Revision ID: 0225_simulation_capacity
Revises: 0224_simulation_robustness
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import SimulationCapacity

revision = "0225_simulation_capacity"
down_revision = "0224_simulation_robustness"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    SimulationCapacity.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.simulation_capacity TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.simulation_capacity TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.simulation_capacity_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.simulation_capacity")).scalar()
    if rows:
        raise RuntimeError(f"{rows} capacity reading rows need revision 0225_simulation_capacity; delete them before downgrading")
    op.drop_table("simulation_capacity", schema="btbs")
