"""Unauthorized assurance. Live trading stays unauthorized.

Revision ID: 0176_security_assurance
Revises: 0175_security_tests
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import SecurityAssurance

revision = "0176_security_assurance"
down_revision = "0175_security_tests"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    SecurityAssurance.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.security_assurance TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.security_assurance TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.security_assurance_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.security_assurance")).scalar()
    if rows:
        raise RuntimeError(f"{rows} security assurance rows need revision 0176; delete them before downgrading")
    op.drop_table("security_assurance", schema="btbs")
