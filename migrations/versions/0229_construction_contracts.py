"""Uncontracted portfolio contract. No fingerprint is stored.

Revision ID: 0229_construction_contracts
Revises: 0228_simulation_assurance
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ConstructionContract

revision = "0229_construction_contracts"
down_revision = "0228_simulation_assurance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ConstructionContract.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.construction_contracts TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.construction_contracts TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.construction_contracts_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.construction_contracts")).scalar()
    if rows:
        raise RuntimeError(f"{rows} portfolio contract rows need revision 0229_construction_contracts; delete them before downgrading")
    op.drop_table("construction_contracts", schema="btbs")
