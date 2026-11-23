"""An unopened shadow deployment. No account is opened.

Revision ID: 0097_paper_release_shadows
Revises: 0096_paper_release_preflights
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PaperReleaseShadow

revision = "0097_paper_release_shadows"
down_revision = "0096_paper_release_preflights"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PaperReleaseShadow.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.paper_release_shadows TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.paper_release_shadows TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.paper_release_shadows_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.paper_release_shadows")).scalar()
    if rows:
        raise RuntimeError(f"{rows} paper release shadows need revision 0097; delete them before downgrading")
    op.drop_table("paper_release_shadows", schema="btbs")
