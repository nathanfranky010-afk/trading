"""An ineligible research candidate. No confidence is stored.

Revision ID: 0088_research_candidates
Revises: 0087_research_priorities
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ResearchCandidate

revision = "0088_research_candidates"
down_revision = "0087_research_priorities"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ResearchCandidate.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.research_candidates TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.research_candidates TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.research_candidates_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.research_candidates")).scalar()
    if rows:
        raise RuntimeError(f"{rows} research candidates need revision 0088; delete them before downgrading")
    op.drop_table("research_candidates", schema="btbs")
