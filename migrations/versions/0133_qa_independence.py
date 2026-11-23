"""Unresolved independence. Shared inputs are not separate review.

Revision ID: 0133_qa_independence
Revises: 0132_qa_statistics
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import QaIndependence

revision = "0133_qa_independence"
down_revision = "0132_qa_statistics"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    QaIndependence.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.qa_independence TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.qa_independence TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.qa_independence_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.qa_independence")).scalar()
    if rows:
        raise RuntimeError(f"{rows} quality independence rows need revision 0133; delete them before downgrading")
    op.drop_table("qa_independence", schema="btbs")
