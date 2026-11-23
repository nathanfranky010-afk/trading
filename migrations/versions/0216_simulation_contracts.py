"""Uncontracted execution model. No fingerprint is stored.

Revision ID: 0216_simulation_contracts
Revises: 0215_data_assurance
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import SimulationContract

revision = "0216_simulation_contracts"
down_revision = "0215_data_assurance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    SimulationContract.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.simulation_contracts TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.simulation_contracts TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.simulation_contracts_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.simulation_contracts")).scalar()
    if rows:
        raise RuntimeError(f"{rows} execution contract rows need revision 0216_simulation_contracts; delete them before downgrading")
    op.drop_table("simulation_contracts", schema="btbs")
