"""A failed paper-release preflight. No worker is started.

Revision ID: 0096_paper_release_preflights
Revises: 0095_paper_release_approvals
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PaperReleasePreflight

revision = "0096_paper_release_preflights"
down_revision = "0095_paper_release_approvals"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PaperReleasePreflight.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.paper_release_preflights TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.paper_release_preflights TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.paper_release_preflights_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.paper_release_preflights")).scalar()
    if rows:
        raise RuntimeError(f"{rows} paper release preflights need revision 0096; delete them before downgrading")
    op.drop_table("paper_release_preflights", schema="btbs")
