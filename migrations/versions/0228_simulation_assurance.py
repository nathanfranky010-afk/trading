"""Unauthorized execution assurance. No strategy is certified.

Revision ID: 0228_simulation_assurance
Revises: 0227_simulation_stress
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import SimulationAssurance

revision = "0228_simulation_assurance"
down_revision = "0227_simulation_stress"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    SimulationAssurance.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.simulation_assurance TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.simulation_assurance TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.simulation_assurance_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.simulation_assurance")).scalar()
    if rows:
        raise RuntimeError(f"{rows} execution assurance rows need revision 0228; delete them before downgrading")
    op.drop_table("simulation_assurance", schema="btbs")
