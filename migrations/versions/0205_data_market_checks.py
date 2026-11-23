"""Unevaluated market integrity. No price is fabricated.

Revision ID: 0205_data_market_checks
Revises: 0204_data_chain_checks
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import DataMarketCheck

revision = "0205_data_market_checks"
down_revision = "0204_data_chain_checks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    DataMarketCheck.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.data_market_checks TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.data_market_checks TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.data_market_checks_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.data_market_checks")).scalar()
    if rows:
        raise RuntimeError(f"{rows} market integrity rows need revision 0205_data_market_checks; delete them before downgrading")
    op.drop_table("data_market_checks", schema="btbs")
