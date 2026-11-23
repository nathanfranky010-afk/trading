"""An uncompared champion reading. No account is opened.

Revision ID: 0089_research_champions
Revises: 0088_research_candidates
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ResearchChampion

revision = "0089_research_champions"
down_revision = "0088_research_candidates"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ResearchChampion.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.research_champions TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.research_champions TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.research_champions_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.research_champions")).scalar()
    if rows:
        raise RuntimeError(f"{rows} research champions need revision 0089; delete them before downgrading")
    op.drop_table("research_champions", schema="btbs")
