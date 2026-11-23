"""An unbudgeted research reading. No limit or spend is stored.

Revision ID: 0084_research_budgets
Revises: 0083_research_workflows
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ResearchBudget

revision = "0084_research_budgets"
down_revision = "0083_research_workflows"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ResearchBudget.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.research_budgets TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.research_budgets TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.research_budgets_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.research_budgets")).scalar()
    if rows:
        raise RuntimeError(f"{rows} research budgets need revision 0084; delete them before downgrading")
    op.drop_table("research_budgets", schema="btbs")
