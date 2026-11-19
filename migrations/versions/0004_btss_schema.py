"""BTSS schema. BTIS and BTAS tables are unchanged.

Revision ID: 0004_btss_schema
Revises: 0003_btas_contracts
Create Date: 2026-11-19
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btss import BtssBase

revision = "0004_btss_schema"
down_revision = "0003_btas_contracts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text("CREATE SCHEMA IF NOT EXISTS btss"))
    bind.execute(sa.text("REVOKE ALL ON SCHEMA btss FROM PUBLIC"))
    bind.execute(sa.text("GRANT ALL ON SCHEMA btss TO btis_migrate"))
    bind.execute(
        sa.text(
            "ALTER DEFAULT PRIVILEGES FOR ROLE btis_migrate IN SCHEMA btss "
            "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO btis_writer"
        )
    )
    bind.execute(
        sa.text(
            "ALTER DEFAULT PRIVILEGES FOR ROLE btis_migrate IN SCHEMA btss "
            "GRANT SELECT ON TABLES TO btis_reader"
        )
    )
    BtssBase.metadata.create_all(bind)


def downgrade() -> None:
    BtssBase.metadata.drop_all(op.get_bind())
    op.execute(sa.text("DROP SCHEMA IF EXISTS btss"))
