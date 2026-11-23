"""Unevaluated statistical QA. Agreement is not a result.

Revision ID: 0132_qa_statistics
Revises: 0131_qa_evidence
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import QaStatistics

revision = "0132_qa_statistics"
down_revision = "0131_qa_evidence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    QaStatistics.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.qa_statistics TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.qa_statistics TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.qa_statistics_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.qa_statistics")).scalar()
    if rows:
        raise RuntimeError(f"{rows} quality statistics need revision 0132; delete them before downgrading")
    op.drop_table("qa_statistics", schema="btbs")
