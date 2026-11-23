"""Unevaluated threat inventory. Likelihood and impact stay empty.

Revision ID: 0165_security_threats
Revises: 0164_recovery_security
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import SecurityThreat

revision = "0165_security_threats"
down_revision = "0164_recovery_security"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    SecurityThreat.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.security_threats TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.security_threats TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.security_threats_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.security_threats")).scalar()
    if rows:
        raise RuntimeError(f"{rows} security threats need revision 0165; delete them before downgrading")
    op.drop_table("security_threats", schema="btbs")
