"""Failed platform security reading. A clear scan is not a certificate.

Revision ID: 0318_platform_security
Revises: 0317_platform_reliability
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PlatformSecurity

revision = "0318_platform_security"
down_revision = "0317_platform_reliability"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PlatformSecurity.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.platform_security TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.platform_security TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.platform_security_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.platform_security")).scalar()
    if rows:
        raise RuntimeError(f"{rows} platform_security rows need revision 0318_platform_security; delete them before downgrading")
    op.drop_table("platform_security", schema="btbs")
