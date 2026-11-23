"""Unverified quality evidence. A missing paper outcome stays empty.

Revision ID: 0131_qa_evidence
Revises: 0130_qa_benchmarks
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import QaEvidence

revision = "0131_qa_evidence"
down_revision = "0130_qa_benchmarks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    QaEvidence.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.qa_evidence TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.qa_evidence TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.qa_evidence_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.qa_evidence")).scalar()
    if rows:
        raise RuntimeError(f"{rows} quality evidence rows need revision 0131; delete them before downgrading")
    op.drop_table("qa_evidence", schema="btbs")
