"""Unverified backups. No dump is taken.

Revision ID: 0154_recovery_backups
Revises: 0153_recovery_requirements
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import RecoveryBackup

revision = "0154_recovery_backups"
down_revision = "0153_recovery_requirements"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    RecoveryBackup.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.recovery_backups TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.recovery_backups TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.recovery_backups_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.recovery_backups")).scalar()
    if rows:
        raise RuntimeError(f"{rows} recovery backups need revision 0154; delete them before downgrading")
    op.drop_table("recovery_backups", schema="btbs")
