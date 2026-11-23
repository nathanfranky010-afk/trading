"""Uncontracted service contract. Alert constants are not an objective.

Revision ID: 0283_reliability_contracts
Revises: 0282_integration_assurance
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ReliabilityContract

revision = "0283_reliability_contracts"
down_revision = "0282_integration_assurance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ReliabilityContract.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.reliability_contracts TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.reliability_contracts TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.reliability_contracts_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.reliability_contracts")).scalar()
    if rows:
        raise RuntimeError(f"{rows} reliability contract rows need revision 0283_reliability_contracts; delete them before downgrading")
    op.drop_table("reliability_contracts", schema="btbs")
