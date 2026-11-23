"""A refused paper-release approval. The Mission 16 decision stays FAIL.

Revision ID: 0095_paper_release_approvals
Revises: 0094_paper_release_evidence
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PaperReleaseApproval

revision = "0095_paper_release_approvals"
down_revision = "0094_paper_release_evidence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PaperReleaseApproval.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.paper_release_approvals TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.paper_release_approvals TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.paper_release_approvals_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.paper_release_approvals")).scalar()
    if rows:
        raise RuntimeError(f"{rows} paper release approvals need revision 0095; delete them before downgrading")
    op.drop_table("paper_release_approvals", schema="btbs")
