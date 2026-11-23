"""Refused recovery security. A clear scan grants no restore right.

Revision ID: 0164_recovery_security
Revises: 0163_recovery_observations
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import RecoverySecurity

revision = "0164_recovery_security"
down_revision = "0163_recovery_observations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    RecoverySecurity.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.recovery_security TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.recovery_security TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.recovery_security_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.recovery_security")).scalar()
    if rows:
        raise RuntimeError(f"{rows} recovery security rows need revision 0164; delete them before downgrading")
    op.drop_table("recovery_security", schema="btbs")
