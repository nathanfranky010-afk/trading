"""An unavailable covariance reading. No shrinkage estimate is stored.

Revision ID: 0048_portfolio_covariances
Revises: 0047_portfolio_datasets
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PortfolioCovariance

revision = "0048_portfolio_covariances"
down_revision = "0047_portfolio_datasets"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PortfolioCovariance.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.portfolio_covariances TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.portfolio_covariances TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.portfolio_covariances_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.portfolio_covariances")).scalar()
    if rows:
        raise RuntimeError(f"{rows} portfolio covariances need revision 0048; delete them before downgrading")
    op.drop_table("portfolio_covariances", schema="btbs")
