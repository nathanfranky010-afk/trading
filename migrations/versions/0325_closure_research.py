"""Unevaluated research handover. Stored runs are not acceptance.

Revision ID: 0325_closure_research
Revises: 0324_closure_architecture
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ClosureResearch

revision = "0325_closure_research"
down_revision = "0324_closure_architecture"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ClosureResearch.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.closure_research TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.closure_research TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.closure_research_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.closure_research")).scalar()
    if rows:
        raise RuntimeError(f"{rows} closure_research rows need revision 0325_closure_research; delete them before downgrading")
    op.drop_table("closure_research", schema="btbs")
