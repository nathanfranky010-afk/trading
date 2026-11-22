"""BTRS schema. BTIS, BTAS, BTSS, and BTBS tables are unchanged.

Revision ID: 0011_btrs_schema
Revises: 0010_runtime_upgrades
Create Date: 2026-11-22
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btrs import BtrsBase

revision = "0011_btrs_schema"
down_revision = "0010_runtime_upgrades"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text("CREATE SCHEMA IF NOT EXISTS btrs"))
    bind.execute(sa.text("REVOKE ALL ON SCHEMA btrs FROM PUBLIC"))
    bind.execute(sa.text("GRANT ALL ON SCHEMA btrs TO btis_migrate"))
    bind.execute(sa.text("GRANT USAGE ON SCHEMA btrs TO btis_writer, btis_reader"))
    bind.execute(
        sa.text(
            "ALTER DEFAULT PRIVILEGES FOR ROLE btis_migrate IN SCHEMA btrs "
            "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO btis_writer"
        )
    )
    bind.execute(
        sa.text(
            "ALTER DEFAULT PRIVILEGES FOR ROLE btis_migrate IN SCHEMA btrs "
            "GRANT SELECT ON TABLES TO btis_reader"
        )
    )
    BtrsBase.metadata.create_all(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA btrs TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON ALL TABLES IN SCHEMA btrs TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA btrs TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btrs.risk_decisions")).scalar()
    if rows:
        raise RuntimeError(f"{rows} risk decisions need revision 0011; delete them before downgrading")
    BtrsBase.metadata.drop_all(bind)
    op.execute(sa.text("DROP SCHEMA IF EXISTS btrs"))
