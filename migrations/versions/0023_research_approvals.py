"""Operator reviews before a paper account. Upstream tables are unchanged.

Revision ID: 0023_research_approvals
Revises: 0022_research_comparisons
Create Date: 2026-11-22
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ResearchApproval

revision = "0023_research_approvals"
down_revision = "0022_research_comparisons"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ResearchApproval.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.research_approvals TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.research_approvals TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.research_approvals_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.research_approvals")).scalar()
    if rows:
        raise RuntimeError(f"{rows} research approvals need revision 0023; delete them before downgrading")
    op.drop_table("research_approvals", schema="btbs")
