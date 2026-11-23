"""Versioned strategy candidates. Upstream research tables are unchanged.

Revision ID: 0024_strategy_candidates
Revises: 0023_research_approvals
Create Date: 2026-11-22
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import StrategyCandidate

revision = "0024_strategy_candidates"
down_revision = "0023_research_approvals"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    StrategyCandidate.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.strategy_candidates TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.strategy_candidates TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.strategy_candidates_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.strategy_candidates")).scalar()
    if rows:
        raise RuntimeError(f"{rows} strategy candidates need revision 0024; delete them before downgrading")
    op.drop_table("strategy_candidates", schema="btbs")
