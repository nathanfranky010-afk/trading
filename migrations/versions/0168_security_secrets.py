"""Unverified secrets. No secret value is stored.

Revision ID: 0168_security_secrets
Revises: 0167_security_isolation
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import SecuritySecret

revision = "0168_security_secrets"
down_revision = "0167_security_isolation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    SecuritySecret.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.security_secrets TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.security_secrets TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.security_secrets_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.security_secrets")).scalar()
    if rows:
        raise RuntimeError(f"{rows} security secret rows need revision 0168; delete them before downgrading")
    op.drop_table("security_secrets", schema="btbs")
