"""A rejected portfolio buy. Upstream books are unchanged.

Revision ID: 0027_portfolio_proposals
Revises: 0026_allocation_methods
Create Date: 2026-11-22
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PortfolioProposal

revision = "0027_portfolio_proposals"
down_revision = "0026_allocation_methods"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PortfolioProposal.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.portfolio_proposals TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.portfolio_proposals TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.portfolio_proposals_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.portfolio_proposals")).scalar()
    if rows:
        raise RuntimeError(f"{rows} portfolio proposals need revision 0027; delete them before downgrading")
    op.drop_table("portfolio_proposals", schema="btbs")
