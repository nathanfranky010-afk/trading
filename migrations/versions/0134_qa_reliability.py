"""Unevaluated quality reliability. Job 109 stays paused.

Revision ID: 0134_qa_reliability
Revises: 0133_qa_independence
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import QaReliability

revision = "0134_qa_reliability"
down_revision = "0133_qa_independence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    QaReliability.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.qa_reliability TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.qa_reliability TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.qa_reliability_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.qa_reliability")).scalar()
    if rows:
        raise RuntimeError(f"{rows} quality reliability rows need revision 0134; delete them before downgrading")
    op.drop_table("qa_reliability", schema="btbs")
