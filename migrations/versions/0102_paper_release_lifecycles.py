"""A rejected release lifecycle. The other states are not written.

Revision ID: 0102_paper_release_lifecycles
Revises: 0101_paper_release_suspensions
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PaperReleaseLifecycle

revision = "0102_paper_release_lifecycles"
down_revision = "0101_paper_release_suspensions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PaperReleaseLifecycle.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.paper_release_lifecycles TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.paper_release_lifecycles TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.paper_release_lifecycles_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.paper_release_lifecycles")).scalar()
    if rows:
        raise RuntimeError(f"{rows} paper release lifecycles need revision 0102; delete them before downgrading")
    op.drop_table("paper_release_lifecycles", schema="btbs")
