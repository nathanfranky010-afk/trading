"""An unreproduced research reading. A code hash of 0 is not a replay.

Revision ID: 0090_research_reproductions
Revises: 0089_research_champions
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ResearchReproduction

revision = "0090_research_reproductions"
down_revision = "0089_research_champions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ResearchReproduction.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.research_reproductions TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.research_reproductions TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.research_reproductions_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.research_reproductions")).scalar()
    if rows:
        raise RuntimeError(f"{rows} research reproductions need revision 0090; delete them before downgrading")
    op.drop_table("research_reproductions", schema="btbs")
