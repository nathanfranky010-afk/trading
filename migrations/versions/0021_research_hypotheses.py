"""Research hypotheses bound to a dataset. Upstream tables are unchanged.

Revision ID: 0021_research_hypotheses
Revises: 0020_research_datasets
Create Date: 2026-11-22
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ResearchHypothesis

revision = "0021_research_hypotheses"
down_revision = "0020_research_datasets"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ResearchHypothesis.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.research_hypotheses TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.research_hypotheses TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.research_hypotheses_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.research_hypotheses")).scalar()
    if rows:
        raise RuntimeError(f"{rows} research hypotheses need revision 0021; delete them before downgrading")
    op.drop_table("research_hypotheses", schema="btbs")
