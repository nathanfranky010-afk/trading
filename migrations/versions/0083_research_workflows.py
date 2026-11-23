"""An unscheduled research workflow. No dependency job is inserted.

Revision ID: 0083_research_workflows
Revises: 0082_research_hypotheses
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ResearchWorkflow

revision = "0083_research_workflows"
down_revision = "0082_research_hypotheses"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ResearchWorkflow.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.research_workflows TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.research_workflows TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.research_workflows_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.research_workflows")).scalar()
    if rows:
        raise RuntimeError(f"{rows} research workflows need revision 0083; delete them before downgrading")
    op.drop_table("research_workflows", schema="btbs")
