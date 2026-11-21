"""BTBS runs on spec 493: widen the parser-supported spec check.

Revision ID: 0009_btbs_spec493
Revises: 0008_btbs_runs
Create Date: 2026-11-20
"""

import sqlalchemy as sa
from alembic import op

revision = "0009_btbs_spec493"
down_revision = "0008_btbs_runs"
branch_labels = None
depends_on = None

NAME = "ck_backtest_runs_parser_supported_spec"


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text(f"ALTER TABLE btbs.backtest_runs DROP CONSTRAINT IF EXISTS {NAME}"))
    bind.execute(sa.text(f"ALTER TABLE btbs.backtest_runs ADD CONSTRAINT {NAME} CHECK (supported_parser = false OR spec_version IN (491, 492, 493))"))


def downgrade() -> None:
    bind = op.get_bind()
    runs = bind.execute(sa.text("SELECT count(*) FROM btbs.backtest_runs WHERE supported_parser AND spec_version = 493")).scalar()
    if runs:
        raise RuntimeError(f"{runs} runs need revision 0009; delete those btbs rows before downgrading")
    bind.execute(sa.text(f"ALTER TABLE btbs.backtest_runs DROP CONSTRAINT IF EXISTS {NAME}"))
    bind.execute(sa.text(f"ALTER TABLE btbs.backtest_runs ADD CONSTRAINT {NAME} CHECK (supported_parser = false OR spec_version IN (491, 492))"))
