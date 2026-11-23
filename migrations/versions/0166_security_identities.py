"""Unauthorized identity. No workload identity is granted.

Revision ID: 0166_security_identities
Revises: 0165_security_threats
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import SecurityIdentity

revision = "0166_security_identities"
down_revision = "0165_security_threats"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    SecurityIdentity.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.security_identities TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.security_identities TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.security_identities_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.security_identities")).scalar()
    if rows:
        raise RuntimeError(f"{rows} security identities need revision 0166; delete them before downgrading")
    op.drop_table("security_identities", schema="btbs")
