"""Unevaluated release reliability. No fault is injected.

Revision ID: 0103_paper_release_reliabilities
Revises: 0102_paper_release_lifecycles
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PaperReleaseReliability

revision = "0103_paper_release_reliabilities"
down_revision = "0102_paper_release_lifecycles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PaperReleaseReliability.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.paper_release_reliabilities TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.paper_release_reliabilities TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.paper_release_reliabilities_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.paper_release_reliabilities")).scalar()
    if rows:
        raise RuntimeError(f"{rows} paper release reliabilities need revision 0103; delete them before downgrading")
    op.drop_table("paper_release_reliabilities", schema="btbs")
