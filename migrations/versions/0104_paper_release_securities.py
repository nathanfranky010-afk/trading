"""A failed release security reading. The signing scan is not an authorization.

Revision ID: 0104_paper_release_securities
Revises: 0103_paper_release_reliabilities
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PaperReleaseSecurity

revision = "0104_paper_release_securities"
down_revision = "0103_paper_release_reliabilities"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PaperReleaseSecurity.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.paper_release_securities TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.paper_release_securities TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.paper_release_securities_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.paper_release_securities")).scalar()
    if rows:
        raise RuntimeError(f"{rows} paper release securities need revision 0104; delete them before downgrading")
    op.drop_table("paper_release_securities", schema="btbs")
