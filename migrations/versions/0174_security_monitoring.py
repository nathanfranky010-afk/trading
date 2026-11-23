"""Unknown security monitoring. Severity stays empty.

Revision ID: 0174_security_monitoring
Revises: 0173_security_controls
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import SecurityMonitoring

revision = "0174_security_monitoring"
down_revision = "0173_security_controls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    SecurityMonitoring.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.security_monitoring TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.security_monitoring TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.security_monitoring_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.security_monitoring")).scalar()
    if rows:
        raise RuntimeError(f"{rows} security monitoring rows need revision 0174; delete them before downgrading")
    op.drop_table("security_monitoring", schema="btbs")
