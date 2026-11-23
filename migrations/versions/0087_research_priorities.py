"""An unprioritized research reading. Information gain stays empty.

Revision ID: 0087_research_priorities
Revises: 0086_research_statistics
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ResearchPriority

revision = "0087_research_priorities"
down_revision = "0086_research_statistics"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ResearchPriority.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.research_priorities TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.research_priorities TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.research_priorities_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.research_priorities")).scalar()
    if rows:
        raise RuntimeError(f"{rows} research priorities need revision 0087; delete them before downgrading")
    op.drop_table("research_priorities", schema="btbs")
