"""Failed impact reading. A stored zero is not an impact.

Revision ID: 0218_simulation_impacts
Revises: 0217_simulation_swaps
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import SimulationImpact

revision = "0218_simulation_impacts"
down_revision = "0217_simulation_swaps"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    SimulationImpact.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.simulation_impacts TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.simulation_impacts TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.simulation_impacts_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.simulation_impacts")).scalar()
    if rows:
        raise RuntimeError(f"{rows} impact reading rows need revision 0218_simulation_impacts; delete them before downgrading")
    op.drop_table("simulation_impacts", schema="btbs")
