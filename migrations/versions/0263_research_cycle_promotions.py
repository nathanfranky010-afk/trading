"""Rejected paper promotion. No account is opened.

Revision ID: 0263_research_cycle_promotions
Revises: 0262_research_cycle_reviews
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ResearchCyclePromotion

revision = "0263_research_cycle_promotions"
down_revision = "0262_research_cycle_reviews"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ResearchCyclePromotion.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.research_cycle_promotions TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.research_cycle_promotions TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.research_cycle_promotions_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.research_cycle_promotions")).scalar()
    if rows:
        raise RuntimeError(f"{rows} promotion rows need revision 0263_research_cycle_promotions; delete them before downgrading")
    op.drop_table("research_cycle_promotions", schema="btbs")
