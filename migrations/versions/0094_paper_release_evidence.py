"""Ineligible release evidence. Run 82 is not copied.

Revision ID: 0094_paper_release_evidence
Revises: 0093_paper_releases
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PaperReleaseEvidence

revision = "0094_paper_release_evidence"
down_revision = "0093_paper_releases"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PaperReleaseEvidence.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.paper_release_evidence TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.paper_release_evidence TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.paper_release_evidence_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.paper_release_evidence")).scalar()
    if rows:
        raise RuntimeError(f"{rows} paper release evidence rows need revision 0094; delete them before downgrading")
    op.drop_table("paper_release_evidence", schema="btbs")
