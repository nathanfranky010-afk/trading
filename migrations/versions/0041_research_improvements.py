"""A blocked research record. The holdout is not searched.

Revision ID: 0041_research_improvements
Revises: 0040_strategy_health
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ResearchImprovement

revision = "0041_research_improvements"
down_revision = "0040_strategy_health"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ResearchImprovement.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.research_improvements TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.research_improvements TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.research_improvements_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.research_improvements")).scalar()
    if rows:
        raise RuntimeError(f"{rows} research improvements need revision 0041; delete them before downgrading")
    op.drop_table("research_improvements", schema="btbs")
