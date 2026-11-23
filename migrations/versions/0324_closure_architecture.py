"""Unevaluated closure architecture. A document is not a closure approval.

Revision ID: 0324_closure_architecture
Revises: 0323_closure_reconciliation
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ClosureArchitecture

revision = "0324_closure_architecture"
down_revision = "0323_closure_reconciliation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ClosureArchitecture.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.closure_architecture TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.closure_architecture TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.closure_architecture_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.closure_architecture")).scalar()
    if rows:
        raise RuntimeError(f"{rows} closure_architecture rows need revision 0324_closure_architecture; delete them before downgrading")
    op.drop_table("closure_architecture", schema="btbs")
