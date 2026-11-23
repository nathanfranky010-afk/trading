"""Failed replay reading. The hole stays uncertified.

Revision ID: 0221_simulation_replays
Revises: 0220_simulation_latencies
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import SimulationReplay

revision = "0221_simulation_replays"
down_revision = "0220_simulation_latencies"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    SimulationReplay.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.simulation_replays TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.simulation_replays TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.simulation_replays_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.simulation_replays")).scalar()
    if rows:
        raise RuntimeError(f"{rows} replay reading rows need revision 0221_simulation_replays; delete them before downgrading")
    op.drop_table("simulation_replays", schema="btbs")
