"""Unevaluated supply chain. A pin is not a vulnerability scan.

Revision ID: 0169_security_supply
Revises: 0168_security_secrets
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import SecuritySupply

revision = "0169_security_supply"
down_revision = "0168_security_secrets"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    SecuritySupply.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.security_supply TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.security_supply TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.security_supply_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.security_supply")).scalar()
    if rows:
        raise RuntimeError(f"{rows} security supply rows need revision 0169; delete them before downgrading")
    op.drop_table("security_supply", schema="btbs")
