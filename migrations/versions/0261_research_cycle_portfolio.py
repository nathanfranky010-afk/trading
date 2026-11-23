"""Unauthorized portfolio impact. Risk is not called.

Revision ID: 0261_research_cycle_portfolio
Revises: 0260_research_cycle_execution
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ResearchCyclePortfolio

revision = "0261_research_cycle_portfolio"
down_revision = "0260_research_cycle_execution"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ResearchCyclePortfolio.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.research_cycle_portfolio TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.research_cycle_portfolio TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.research_cycle_portfolio_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.research_cycle_portfolio")).scalar()
    if rows:
        raise RuntimeError(f"{rows} portfolio impact rows need revision 0261_research_cycle_portfolio; delete them before downgrading")
    op.drop_table("research_cycle_portfolio", schema="btbs")
