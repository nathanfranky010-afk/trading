"""Auth schema: users and API tokens. BTIS, BTAS, BTSS, and BTBS tables are unchanged.

Revision ID: 0006_auth_schema
Revises: 0005_btbs_schema
Create Date: 2026-11-20
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.auth import AuthBase

revision = "0006_auth_schema"
down_revision = "0005_btbs_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text("CREATE SCHEMA IF NOT EXISTS auth"))
    bind.execute(sa.text("REVOKE ALL ON SCHEMA auth FROM PUBLIC"))
    bind.execute(sa.text("GRANT ALL ON SCHEMA auth TO btis_migrate"))
    bind.execute(sa.text("GRANT USAGE ON SCHEMA auth TO btis_writer, btis_reader"))
    bind.execute(
        sa.text(
            "ALTER DEFAULT PRIVILEGES FOR ROLE btis_migrate IN SCHEMA auth "
            "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO btis_writer"
        )
    )
    bind.execute(
        sa.text(
            "ALTER DEFAULT PRIVILEGES FOR ROLE btis_migrate IN SCHEMA auth "
            "GRANT SELECT ON TABLES TO btis_reader"
        )
    )
    bind.execute(
        sa.text(
            "ALTER DEFAULT PRIVILEGES FOR ROLE btis_migrate IN SCHEMA auth "
            "GRANT USAGE, SELECT ON SEQUENCES TO btis_writer"
        )
    )
    AuthBase.metadata.create_all(bind)


def downgrade() -> None:
    bind = op.get_bind()
    AuthBase.metadata.drop_all(bind)
    bind.execute(sa.text("DROP SCHEMA IF EXISTS auth"))
