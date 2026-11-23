"""A refused research promotion. The Mission 16 decision stays FAIL.

Revision ID: 0091_research_promotions
Revises: 0090_research_reproductions
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ResearchPromotion

revision = "0091_research_promotions"
down_revision = "0090_research_reproductions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ResearchPromotion.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.research_promotions TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.research_promotions TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.research_promotions_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.research_promotions")).scalar()
    if rows:
        raise RuntimeError(f"{rows} research promotions need revision 0091; delete them before downgrading")
    op.drop_table("research_promotions", schema="btbs")
