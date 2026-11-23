"""A refused allocation-policy promotion. No policy is activated.

Revision ID: 0057_portfolio_policy_requests
Revises: 0056_portfolio_experiments
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PortfolioPolicyRequest

revision = "0057_portfolio_policy_requests"
down_revision = "0056_portfolio_experiments"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PortfolioPolicyRequest.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.portfolio_policy_requests TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.portfolio_policy_requests TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.portfolio_policy_requests_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.portfolio_policy_requests")).scalar()
    if rows:
        raise RuntimeError(f"{rows} portfolio policy requests need revision 0057; delete them before downgrading")
    op.drop_table("portfolio_policy_requests", schema="btbs")
