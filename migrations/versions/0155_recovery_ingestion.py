"""Failed ingestion recovery. The missing blocks stay absent.

Revision ID: 0155_recovery_ingestion
Revises: 0154_recovery_backups
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import RecoveryIngestion

revision = "0155_recovery_ingestion"
down_revision = "0154_recovery_backups"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    RecoveryIngestion.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.recovery_ingestion TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.recovery_ingestion TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.recovery_ingestion_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.recovery_ingestion")).scalar()
    if rows:
        raise RuntimeError(f"{rows} recovery ingestion rows need revision 0155; delete them before downgrading")
    op.drop_table("recovery_ingestion", schema="btbs")
