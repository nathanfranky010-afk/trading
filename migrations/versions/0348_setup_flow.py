"""Store an optional new-signal policy and a backtest link on a strategy review.

Revision ID: 0348_setup_flow
Revises: 0347_compatible_parser
Create Date: 2026-12-01

The policy is off until a person confirms it. execution_enabled is unchanged.
"""

import sqlalchemy as sa
from alembic import op

revision = "0348_setup_flow"
down_revision = "0347_compatible_parser"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text("ALTER TABLE btps.paper_workers ADD COLUMN IF NOT EXISTS auto_validate BOOLEAN NOT NULL DEFAULT false"))
    bind.execute(sa.text("ALTER TABLE btps.paper_workers ADD COLUMN IF NOT EXISTS auto_validate_hours INTEGER"))
    bind.execute(sa.text("ALTER TABLE btps.paper_workers ADD COLUMN IF NOT EXISTS auto_validate_limit INTEGER"))
    bind.execute(sa.text("ALTER TABLE btps.paper_workers ADD COLUMN IF NOT EXISTS auto_validate_since TIMESTAMPTZ"))
    bind.execute(sa.text("ALTER TABLE btps.paper_workers DROP CONSTRAINT IF EXISTS auto_validate_set"))
    bind.execute(
        sa.text(
            "ALTER TABLE btps.paper_workers ADD CONSTRAINT auto_validate_set CHECK ("
            "auto_validate = false OR (auto_validate_hours > 0 AND auto_validate_limit > 0 AND auto_validate_since IS NOT NULL))"
        )
    )
    bind.execute(sa.text("ALTER TABLE btss.strategy_reviews ADD COLUMN IF NOT EXISTS backtest_run_id BIGINT"))
    bind.execute(sa.text("ALTER TABLE btss.strategy_reviews DROP CONSTRAINT IF EXISTS fk_strategy_reviews_backtest_run"))
    bind.execute(
        sa.text(
            "ALTER TABLE btss.strategy_reviews ADD CONSTRAINT fk_strategy_reviews_backtest_run "
            "FOREIGN KEY (backtest_run_id) REFERENCES btbs.backtest_runs (id) ON DELETE SET NULL"
        )
    )


def downgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text("ALTER TABLE btss.strategy_reviews DROP CONSTRAINT IF EXISTS fk_strategy_reviews_backtest_run"))
    bind.execute(sa.text("ALTER TABLE btss.strategy_reviews DROP COLUMN IF EXISTS backtest_run_id"))
    bind.execute(sa.text("ALTER TABLE btps.paper_workers DROP CONSTRAINT IF EXISTS auto_validate_set"))
    bind.execute(sa.text("ALTER TABLE btps.paper_workers DROP COLUMN IF EXISTS auto_validate_since"))
    bind.execute(sa.text("ALTER TABLE btps.paper_workers DROP COLUMN IF EXISTS auto_validate_limit"))
    bind.execute(sa.text("ALTER TABLE btps.paper_workers DROP COLUMN IF EXISTS auto_validate_hours"))
    bind.execute(sa.text("ALTER TABLE btps.paper_workers DROP COLUMN IF EXISTS auto_validate"))
