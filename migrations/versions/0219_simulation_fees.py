"""Failed fee reading. No fee is invented.

Revision ID: 0219_simulation_fees
Revises: 0218_simulation_impacts
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import SimulationFee

revision = "0219_simulation_fees"
down_revision = "0218_simulation_impacts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    SimulationFee.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.simulation_fees TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.simulation_fees TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.simulation_fees_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.simulation_fees")).scalar()
    if rows:
        raise RuntimeError(f"{rows} fee reading rows need revision 0219_simulation_fees; delete them before downgrading")
    op.drop_table("simulation_fees", schema="btbs")
