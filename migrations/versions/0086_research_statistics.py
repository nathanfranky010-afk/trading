"""An unevaluated statistical reading. No significance is stored.

Revision ID: 0086_research_statistics
Revises: 0085_research_experiments
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ResearchStatistic

revision = "0086_research_statistics"
down_revision = "0085_research_experiments"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ResearchStatistic.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.research_statistics TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.research_statistics TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.research_statistics_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.research_statistics")).scalar()
    if rows:
        raise RuntimeError(f"{rows} research statistics need revision 0086; delete them before downgrading")
    op.drop_table("research_statistics", schema="btbs")
