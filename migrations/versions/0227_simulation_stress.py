"""Unrun execution stress test. A clear scan is not an execution stress test.

Revision ID: 0227_simulation_stress
Revises: 0226_simulation_certifications
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import SimulationStress

revision = "0227_simulation_stress"
down_revision = "0226_simulation_certifications"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    SimulationStress.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.simulation_stress TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.simulation_stress TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.simulation_stress_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.simulation_stress")).scalar()
    if rows:
        raise RuntimeError(f"{rows} execution stress rows need revision 0227; delete them before downgrading")
    op.drop_table("simulation_stress", schema="btbs")
