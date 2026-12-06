"""Record why a stored regime label was or was not rewritten. Existing rows stay.

Revision ID: 0357_regime_map_note
Revises: 0356_signal_target
Create Date: 2026-12-06

regime_map_note is null on every signal written before this column. The publisher
fills it when the regime map is on. The migration refuses database name btis and
any name that does not end with _test.
"""

import sqlalchemy as sa
from alembic import op

from app.database.research_guard import assert_migration_database

revision = "0357_regime_map_note"
down_revision = "0356_signal_target"
branch_labels = None
depends_on = None


def upgrade() -> None:
    _refuse()
    op.execute(sa.text("ALTER TABLE btss.strategy_signals ADD COLUMN IF NOT EXISTS regime_map_note TEXT"))


def downgrade() -> None:
    _refuse()
    op.execute(sa.text("ALTER TABLE btss.strategy_signals DROP COLUMN IF EXISTS regime_map_note"))


def _refuse() -> None:
    name = op.get_bind().execute(sa.text("SELECT current_database()")).scalar()
    assert_migration_database(None if name is None else str(name))
