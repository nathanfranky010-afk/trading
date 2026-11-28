"""Grant schema usage on btss and btbs. Tables are unchanged.

Revision ID: 0346_schema_usage
Revises: 0345_telegram_delivery
Create Date: 2026-11-28

0004 and 0005 grant the schemas to btis_migrate and set default table
privileges, but never GRANT USAGE to btis_writer or btis_reader. Table
grants from later revisions cannot be used without that. These statements
are safe to run again. Downgrade revokes schema USAGE only. Table and
sequence grants stay, because earlier revisions already own them.
"""

import sqlalchemy as sa
from alembic import op

revision = "0346_schema_usage"
down_revision = "0345_telegram_delivery"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text("GRANT USAGE ON SCHEMA btss TO btis_writer, btis_reader"))
    bind.execute(sa.text("GRANT USAGE ON SCHEMA btbs TO btis_writer, btis_reader"))
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA btss TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA btbs TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON ALL TABLES IN SCHEMA btss TO btis_reader"))
    bind.execute(sa.text("GRANT SELECT ON ALL TABLES IN SCHEMA btbs TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA btss TO btis_writer"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA btbs TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text("REVOKE USAGE ON SCHEMA btss FROM btis_writer, btis_reader"))
    bind.execute(sa.text("REVOKE USAGE ON SCHEMA btbs FROM btis_writer, btis_reader"))
