"""An unrun research experiment. Run 82 is not copied.

Revision ID: 0085_research_experiments
Revises: 0084_research_budgets
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ResearchExperiment

revision = "0085_research_experiments"
down_revision = "0084_research_budgets"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ResearchExperiment.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.research_experiments TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.research_experiments TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.research_experiments_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.research_experiments")).scalar()
    if rows:
        raise RuntimeError(f"{rows} research experiments need revision 0085; delete them before downgrading")
    op.drop_table("research_experiments", schema="btbs")
