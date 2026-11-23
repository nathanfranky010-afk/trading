"""Unauthorized control. Reactivation stays refused.

Revision ID: 0173_security_controls
Revises: 0172_security_rpc
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import SecurityControl

revision = "0173_security_controls"
down_revision = "0172_security_rpc"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    SecurityControl.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.security_controls TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.security_controls TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.security_controls_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.security_controls")).scalar()
    if rows:
        raise RuntimeError(f"{rows} security control rows need revision 0173; delete them before downgrading")
    op.drop_table("security_controls", schema="btbs")
