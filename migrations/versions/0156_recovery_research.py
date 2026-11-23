"""Unevaluated research reconstruction. Placeholder hashes stay unverifiable.

Revision ID: 0156_recovery_research
Revises: 0155_recovery_ingestion
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import RecoveryResearch

revision = "0156_recovery_research"
down_revision = "0155_recovery_ingestion"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    RecoveryResearch.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.recovery_research TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.recovery_research TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.recovery_research_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.recovery_research")).scalar()
    if rows:
        raise RuntimeError(f"{rows} recovery research rows need revision 0156; delete them before downgrading")
    op.drop_table("recovery_research", schema="btbs")
