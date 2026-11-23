"""Uncontracted quality obligations. No quality score is stored.

Revision ID: 0129_qa_contracts
Revises: 0128_agent_reliability
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import QaContract

revision = "0129_qa_contracts"
down_revision = "0128_agent_reliability"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    QaContract.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.qa_contracts TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.qa_contracts TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.qa_contracts_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.qa_contracts")).scalar()
    if rows:
        raise RuntimeError(f"{rows} quality contracts need revision 0129; delete them before downgrading")
    op.drop_table("qa_contracts", schema="btbs")
