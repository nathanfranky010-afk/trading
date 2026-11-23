"""Research comparisons. Upstream tables are unchanged.

Revision ID: 0022_research_comparisons
Revises: 0021_research_hypotheses
Create Date: 2026-11-22
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ResearchComparison

revision = "0022_research_comparisons"
down_revision = "0021_research_hypotheses"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ResearchComparison.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.research_comparisons TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.research_comparisons TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.research_comparisons_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.research_comparisons")).scalar()
    if rows:
        raise RuntimeError(f"{rows} research comparisons need revision 0022; delete them before downgrading")
    op.drop_table("research_comparisons", schema="btbs")
