"""Virtual portfolio weights. Upstream candidate rows are unchanged.

Revision ID: 0025_portfolio_versions
Revises: 0024_strategy_candidates
Create Date: 2026-11-22
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PortfolioVersion, PortfolioWeight

revision = "0025_portfolio_versions"
down_revision = "0024_strategy_candidates"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PortfolioVersion.__table__.create(bind)
    PortfolioWeight.__table__.create(bind)
    for table in ("portfolio_versions", "portfolio_weights"):
        bind.execute(sa.text(f"GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.{table} TO btis_writer"))
        bind.execute(sa.text(f"GRANT SELECT ON btbs.{table} TO btis_reader"))
        bind.execute(sa.text(f"GRANT USAGE, SELECT ON SEQUENCE btbs.{table}_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.portfolio_versions")).scalar()
    if rows:
        raise RuntimeError(f"{rows} portfolio versions need revision 0025; delete them before downgrading")
    op.drop_table("portfolio_weights", schema="btbs")
    op.drop_table("portfolio_versions", schema="btbs")
