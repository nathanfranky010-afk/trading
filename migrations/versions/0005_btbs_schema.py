"""BTBS schema. BTIS, BTAS, and BTSS tables are unchanged.

Revision ID: 0005_btbs_schema
Revises: 0004_btss_schema
Create Date: 2026-11-19
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import BtbsBase

revision = "0005_btbs_schema"
down_revision = "0004_btss_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text("CREATE SCHEMA IF NOT EXISTS btbs"))
    bind.execute(sa.text("REVOKE ALL ON SCHEMA btbs FROM PUBLIC"))
    bind.execute(sa.text("GRANT ALL ON SCHEMA btbs TO btis_migrate"))
    bind.execute(
        sa.text(
            "ALTER DEFAULT PRIVILEGES FOR ROLE btis_migrate IN SCHEMA btbs "
            "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO btis_writer"
        )
    )
    bind.execute(
        sa.text(
            "ALTER DEFAULT PRIVILEGES FOR ROLE btis_migrate IN SCHEMA btbs "
            "GRANT SELECT ON TABLES TO btis_reader"
        )
    )
    BtbsBase.metadata.create_all(bind)


def downgrade() -> None:
    BtbsBase.metadata.drop_all(op.get_bind())
    op.execute(sa.text("DROP SCHEMA IF EXISTS btbs"))
