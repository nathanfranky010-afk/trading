"""Post identity and X-read usage for outside signals. execution_enabled stays false.

Revision ID: 0354_outside_signal_posts
Revises: 0353_x_trader_signals
Create Date: 2026-12-06

The collector dedupes on post_id. Manual rows leave that column null.
cost_in_usd_ticks follows the xAI usage field: 10000000000 ticks is one US dollar.
The migration refuses database name btis and any name that does not end with _test.
"""

import sqlalchemy as sa
from alembic import op

from app.database.research_guard import assert_migration_database

revision = "0354_outside_signal_posts"
down_revision = "0353_x_trader_signals"
branch_labels = None
depends_on = None


def upgrade() -> None:
    _refuse()
    op.execute(sa.text("ALTER TABLE btis.outside_signals ADD COLUMN IF NOT EXISTS post_id TEXT"))
    op.execute(sa.text("ALTER TABLE btis.outside_signals ADD COLUMN IF NOT EXISTS post_url TEXT"))
    op.execute(sa.text("ALTER TABLE btis.outside_signals ADD COLUMN IF NOT EXISTS raw_text TEXT"))
    op.execute(
        sa.text(
            "CREATE UNIQUE INDEX IF NOT EXISTS outside_signal_post_id "
            "ON btis.outside_signals (post_id) WHERE post_id IS NOT NULL"
        )
    )
    op.execute(
        sa.text(
            "CREATE TABLE IF NOT EXISTS btis.outside_signal_usage ("
            "id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY, "
            "recorded_at TIMESTAMPTZ NOT NULL, "
            "source TEXT NOT NULL, "
            "calls INTEGER NOT NULL, "
            "tokens INTEGER NOT NULL, "
            "posts_fetched INTEGER NOT NULL, "
            "users_fetched INTEGER NOT NULL, "
            "cost_in_usd_ticks BIGINT NOT NULL, "
            "execution_enabled BOOLEAN NOT NULL DEFAULT FALSE, "
            "CONSTRAINT outside_signal_usage_execution CHECK (execution_enabled = FALSE))"
        )
    )


def downgrade() -> None:
    _refuse()
    op.execute(sa.text("DROP TABLE IF EXISTS btis.outside_signal_usage"))
    op.execute(sa.text("DROP INDEX IF EXISTS btis.outside_signal_post_id"))
    op.execute(sa.text("ALTER TABLE btis.outside_signals DROP COLUMN IF EXISTS raw_text"))
    op.execute(sa.text("ALTER TABLE btis.outside_signals DROP COLUMN IF EXISTS post_url"))
    op.execute(sa.text("ALTER TABLE btis.outside_signals DROP COLUMN IF EXISTS post_id"))


def _refuse() -> None:
    name = op.get_bind().execute(sa.text("SELECT current_database()")).scalar()
    assert_migration_database(None if name is None else str(name))
