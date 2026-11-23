"""Unauthorized review. No agent certifies itself.

Revision ID: 0262_research_cycle_reviews
Revises: 0261_research_cycle_portfolio
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ResearchCycleReview

revision = "0262_research_cycle_reviews"
down_revision = "0261_research_cycle_portfolio"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ResearchCycleReview.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.research_cycle_reviews TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.research_cycle_reviews TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.research_cycle_reviews_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.research_cycle_reviews")).scalar()
    if rows:
        raise RuntimeError(f"{rows} review rows need revision 0262_research_cycle_reviews; delete them before downgrading")
    op.drop_table("research_cycle_reviews", schema="btbs")
