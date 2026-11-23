"""Unevaluated strategy revision. Code hash 0 is not rewritten.

Revision ID: 0258_research_cycle_revisions
Revises: 0257_research_cycle_experiments
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ResearchCycleRevision

revision = "0258_research_cycle_revisions"
down_revision = "0257_research_cycle_experiments"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ResearchCycleRevision.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.research_cycle_revisions TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.research_cycle_revisions TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.research_cycle_revisions_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.research_cycle_revisions")).scalar()
    if rows:
        raise RuntimeError(f"{rows} revision rows need revision 0258_research_cycle_revisions; delete them before downgrading")
    op.drop_table("research_cycle_revisions", schema="btbs")
