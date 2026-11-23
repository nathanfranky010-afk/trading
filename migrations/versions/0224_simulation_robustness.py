"""Unevaluated robustness reading. No reshuffle is run.

Revision ID: 0224_simulation_robustness
Revises: 0223_simulation_paper
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import SimulationRobustness

revision = "0224_simulation_robustness"
down_revision = "0223_simulation_paper"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    SimulationRobustness.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.simulation_robustness TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.simulation_robustness TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.simulation_robustness_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.simulation_robustness")).scalar()
    if rows:
        raise RuntimeError(f"{rows} robustness reading rows need revision 0224_simulation_robustness; delete them before downgrading")
    op.drop_table("simulation_robustness", schema="btbs")
