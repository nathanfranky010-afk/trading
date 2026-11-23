"""Refused quality security. A clear scan does not grant a tool.

Revision ID: 0135_qa_security
Revises: 0134_qa_reliability
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import QaSecurity

revision = "0135_qa_security"
down_revision = "0134_qa_reliability"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    QaSecurity.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.qa_security TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.qa_security TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.qa_security_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.qa_security")).scalar()
    if rows:
        raise RuntimeError(f"{rows} quality security rows need revision 0135; delete them before downgrading")
    op.drop_table("qa_security", schema="btbs")
