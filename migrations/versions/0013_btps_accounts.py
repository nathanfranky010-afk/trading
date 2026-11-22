"""BTPS paper accounts. BTIS, BTAS, BTSS, BTBS, and BTRS tables are unchanged.

Revision ID: 0013_btps_accounts
Revises: 0012_btrs_signal_actions
Create Date: 2026-11-22
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btps import BtpsBase

revision = "0013_btps_accounts"
down_revision = "0012_btrs_signal_actions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text("CREATE SCHEMA IF NOT EXISTS btps"))
    bind.execute(sa.text("REVOKE ALL ON SCHEMA btps FROM PUBLIC"))
    bind.execute(sa.text("GRANT ALL ON SCHEMA btps TO btis_migrate"))
    bind.execute(sa.text("GRANT USAGE ON SCHEMA btps TO btis_writer, btis_reader"))
    bind.execute(
        sa.text(
            "ALTER DEFAULT PRIVILEGES FOR ROLE btis_migrate IN SCHEMA btps "
            "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO btis_writer"
        )
    )
    bind.execute(
        sa.text(
            "ALTER DEFAULT PRIVILEGES FOR ROLE btis_migrate IN SCHEMA btps "
            "GRANT SELECT ON TABLES TO btis_reader"
        )
    )
    BtpsBase.metadata.create_all(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA btps TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON ALL TABLES IN SCHEMA btps TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA btps TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btps.paper_accounts")).scalar()
    if rows:
        raise RuntimeError(f"{rows} paper accounts need revision 0013; delete them before downgrading")
    BtpsBase.metadata.drop_all(bind)
    op.execute(sa.text("DROP SCHEMA IF EXISTS btps"))
