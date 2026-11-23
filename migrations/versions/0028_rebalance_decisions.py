"""Rebalance decisions. An unchanged cash book stores no trade.

Revision ID: 0028_rebalance_decisions
Revises: 0027_portfolio_proposals
Create Date: 2026-11-22
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import RebalanceDecision

revision = "0028_rebalance_decisions"
down_revision = "0027_portfolio_proposals"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    RebalanceDecision.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.rebalance_decisions TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.rebalance_decisions TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.rebalance_decisions_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.rebalance_decisions")).scalar()
    if rows:
        raise RuntimeError(f"{rows} rebalance decisions need revision 0028; delete them before downgrading")
    op.drop_table("rebalance_decisions", schema="btbs")
