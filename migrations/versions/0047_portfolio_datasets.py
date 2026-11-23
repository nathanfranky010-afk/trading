"""A rejected portfolio dataset. Missing returns are not filled.

Revision ID: 0047_portfolio_datasets
Revises: 0046_operational_reports
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PortfolioDataset

revision = "0047_portfolio_datasets"
down_revision = "0046_operational_reports"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PortfolioDataset.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.portfolio_datasets TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.portfolio_datasets TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.portfolio_datasets_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.portfolio_datasets")).scalar()
    if rows:
        raise RuntimeError(f"{rows} portfolio datasets need revision 0047; delete them before downgrading")
    op.drop_table("portfolio_datasets", schema="btbs")
