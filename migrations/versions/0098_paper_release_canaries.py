"""A refused canary deployment. No account is opened.

Revision ID: 0098_paper_release_canaries
Revises: 0097_paper_release_shadows
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PaperReleaseCanary

revision = "0098_paper_release_canaries"
down_revision = "0097_paper_release_shadows"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PaperReleaseCanary.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.paper_release_canaries TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.paper_release_canaries TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.paper_release_canaries_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.paper_release_canaries")).scalar()
    if rows:
        raise RuntimeError(f"{rows} paper release canaries need revision 0098; delete them before downgrading")
    op.drop_table("paper_release_canaries", schema="btbs")
