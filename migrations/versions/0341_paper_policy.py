"""Store the paper policy choices on the worker and the replay. Live execution stays off.

Revision ID: 0341_paper_policy
Revises: 0340_strategy_review
Create Date: 2026-11-25
"""

import sqlalchemy as sa
from alembic import op

revision = "0341_paper_policy"
down_revision = "0340_strategy_review"
branch_labels = None
depends_on = None

FLAGS = (
    "enforce_reserve",
    "require_expiry",
    "require_quote",
    "require_regime",
    "require_correlation",
    "require_volatility",
    "require_drawdown",
)


def upgrade() -> None:
    bind = op.get_bind()
    for table in ("paper_workers", "paper_replay_runs"):
        for name in FLAGS:
            bind.execute(sa.text(f"ALTER TABLE btps.{table} ADD COLUMN IF NOT EXISTS {name} BOOLEAN NOT NULL DEFAULT true"))
        bind.execute(sa.text(f"ALTER TABLE btps.{table} ADD COLUMN IF NOT EXISTS max_spot_age_blocks INTEGER NOT NULL DEFAULT 5"))
        bind.execute(sa.text(f"ALTER TABLE btps.{table} ADD COLUMN IF NOT EXISTS max_drawdown_rao NUMERIC(78, 0)"))
        _check(bind, table, "spot_age", "max_spot_age_blocks >= 0")
        _check(bind, table, "drawdown_cap", "max_drawdown_rao IS NULL OR max_drawdown_rao > 0")


def downgrade() -> None:
    bind = op.get_bind()
    for table in ("paper_replay_runs", "paper_workers"):
        for name in ("spot_age", "drawdown_cap"):
            bind.execute(sa.text(f"ALTER TABLE btps.{table} DROP CONSTRAINT IF EXISTS ck_{table}_{name}"))
        bind.execute(sa.text(f"ALTER TABLE btps.{table} DROP COLUMN IF EXISTS max_drawdown_rao"))
        bind.execute(sa.text(f"ALTER TABLE btps.{table} DROP COLUMN IF EXISTS max_spot_age_blocks"))
        for name in FLAGS:
            bind.execute(sa.text(f"ALTER TABLE btps.{table} DROP COLUMN IF EXISTS {name}"))


def _check(bind, table: str, name: str, expression: str) -> None:
    constraint = f"ck_{table}_{name}"
    bind.execute(sa.text(f"ALTER TABLE btps.{table} DROP CONSTRAINT IF EXISTS {constraint}"))
    bind.execute(sa.text(f"ALTER TABLE btps.{table} ADD CONSTRAINT {constraint} CHECK ({expression})"))
