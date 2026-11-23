"""Unevaluated statistics. The holdout is not searched.

Revision ID: 0259_research_cycle_statistics
Revises: 0258_research_cycle_revisions
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ResearchCycleStatistic

revision = "0259_research_cycle_statistics"
down_revision = "0258_research_cycle_revisions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ResearchCycleStatistic.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.research_cycle_statistics TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.research_cycle_statistics TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.research_cycle_statistics_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.research_cycle_statistics")).scalar()
    if rows:
        raise RuntimeError(f"{rows} statistics rows need revision 0259_research_cycle_statistics; delete them before downgrading")
    op.drop_table("research_cycle_statistics", schema="btbs")
