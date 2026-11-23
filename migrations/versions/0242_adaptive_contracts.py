"""Uncontracted monitoring contract. No baseline is stored.

Revision ID: 0242_adaptive_contracts
Revises: 0241_construction_assurance
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AdaptiveContract

revision = "0242_adaptive_contracts"
down_revision = "0241_construction_assurance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AdaptiveContract.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.adaptive_contracts TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.adaptive_contracts TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.adaptive_contracts_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.adaptive_contracts")).scalar()
    if rows:
        raise RuntimeError(f"{rows} monitoring contract rows need revision 0242_adaptive_contracts; delete them before downgrading")
    op.drop_table("adaptive_contracts", schema="btbs")
