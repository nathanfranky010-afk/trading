"""Unevaluated isolation. Schema names are not a network policy.

Revision ID: 0167_security_isolation
Revises: 0166_security_identities
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import SecurityIsolation

revision = "0167_security_isolation"
down_revision = "0166_security_identities"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    SecurityIsolation.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.security_isolation TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.security_isolation TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.security_isolation_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.security_isolation")).scalar()
    if rows:
        raise RuntimeError(f"{rows} security isolation rows need revision 0167; delete them before downgrading")
    op.drop_table("security_isolation", schema="btbs")
