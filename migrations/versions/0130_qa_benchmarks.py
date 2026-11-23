"""Unevaluated quality benchmarks. No fixture block is fabricated.

Revision ID: 0130_qa_benchmarks
Revises: 0129_qa_contracts
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import QaBenchmark

revision = "0130_qa_benchmarks"
down_revision = "0129_qa_contracts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    QaBenchmark.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.qa_benchmarks TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.qa_benchmarks TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.qa_benchmarks_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.qa_benchmarks")).scalar()
    if rows:
        raise RuntimeError(f"{rows} quality benchmarks need revision 0130; delete them before downgrading")
    op.drop_table("qa_benchmarks", schema="btbs")
