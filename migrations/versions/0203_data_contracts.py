"""Uncontracted data-quality policy. No fingerprint is stored.

Revision ID: 0203_data_contracts
Revises: 0202_release_assurance
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import DataContract

revision = "0203_data_contracts"
down_revision = "0202_release_assurance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    DataContract.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.data_contracts TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.data_contracts TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.data_contracts_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.data_contracts")).scalar()
    if rows:
        raise RuntimeError(f"{rows} data contract rows need revision 0203_data_contracts; delete them before downgrading")
    op.drop_table("data_contracts", schema="btbs")
