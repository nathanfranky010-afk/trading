"""Unevaluated latency reading. Inclusion is not measured.

Revision ID: 0220_simulation_latencies
Revises: 0219_simulation_fees
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import SimulationLatency

revision = "0220_simulation_latencies"
down_revision = "0219_simulation_fees"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    SimulationLatency.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.simulation_latencies TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.simulation_latencies TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.simulation_latencies_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.simulation_latencies")).scalar()
    if rows:
        raise RuntimeError(f"{rows} latency reading rows need revision 0220_simulation_latencies; delete them before downgrading")
    op.drop_table("simulation_latencies", schema="btbs")
