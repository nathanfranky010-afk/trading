"""Unevaluated subnet identity. Metadata stays one block.

Revision ID: 0206_data_subnet_checks
Revises: 0205_data_market_checks
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import DataSubnetCheck

revision = "0206_data_subnet_checks"
down_revision = "0205_data_market_checks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    DataSubnetCheck.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.data_subnet_checks TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.data_subnet_checks TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.data_subnet_checks_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.data_subnet_checks")).scalar()
    if rows:
        raise RuntimeError(f"{rows} subnet identity rows need revision 0206_data_subnet_checks; delete them before downgrading")
    op.drop_table("data_subnet_checks", schema="btbs")
