"""A rejected paper release. No package is built.

Revision ID: 0093_paper_releases
Revises: 0092_research_recoveries
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PaperRelease

revision = "0093_paper_releases"
down_revision = "0092_research_recoveries"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PaperRelease.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.paper_releases TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.paper_releases TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.paper_releases_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.paper_releases")).scalar()
    if rows:
        raise RuntimeError(f"{rows} paper releases need revision 0093; delete them before downgrading")
    op.drop_table("paper_releases", schema="btbs")
