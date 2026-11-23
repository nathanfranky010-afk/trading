"""BTES dry-run schema. Upstream tables are unchanged.

Revision ID: 0017_btes_schema
Revises: 0016_btps_orders
Create Date: 2026-11-22
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btes import BtesBase

revision = "0017_btes_schema"
down_revision = "0016_btps_orders"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text("CREATE SCHEMA IF NOT EXISTS btes"))
    bind.execute(sa.text("REVOKE ALL ON SCHEMA btes FROM PUBLIC"))
    bind.execute(sa.text("GRANT ALL ON SCHEMA btes TO btis_migrate"))
    bind.execute(sa.text("GRANT USAGE ON SCHEMA btes TO btis_writer, btis_reader"))
    bind.execute(
        sa.text(
            "ALTER DEFAULT PRIVILEGES FOR ROLE btis_migrate IN SCHEMA btes "
            "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO btis_writer"
        )
    )
    bind.execute(
        sa.text(
            "ALTER DEFAULT PRIVILEGES FOR ROLE btis_migrate IN SCHEMA btes "
            "GRANT SELECT ON TABLES TO btis_reader"
        )
    )
    BtesBase.metadata.create_all(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA btes TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON ALL TABLES IN SCHEMA btes TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA btes TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btes.execution_orders")).scalar()
    if rows:
        raise RuntimeError(f"{rows} dry-run orders need revision 0017; delete them before downgrading")
    BtesBase.metadata.drop_all(bind)
    op.execute(sa.text("DROP SCHEMA IF EXISTS btes"))
