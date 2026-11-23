"""Failed canonical history. The measured hole stays visible.

Revision ID: 0204_data_chain_checks
Revises: 0203_data_contracts
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import DataChainCheck

revision = "0204_data_chain_checks"
down_revision = "0203_data_contracts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    DataChainCheck.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.data_chain_checks TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.data_chain_checks TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.data_chain_checks_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.data_chain_checks")).scalar()
    if rows:
        raise RuntimeError(f"{rows} canonical history rows need revision 0204_data_chain_checks; delete them before downgrading")
    op.drop_table("data_chain_checks", schema="btbs")
