"""Risk decisions can record a rejected HOLD, NO_SIGNAL, or BLOCKED signal.

Revision ID: 0012_btrs_signal_actions
Revises: 0011_btrs_schema
Create Date: 2026-11-22
"""

import sqlalchemy as sa
from alembic import op

revision = "0012_btrs_signal_actions"
down_revision = "0011_btrs_schema"
branch_labels = None
depends_on = None

NAME = "ck_risk_decisions_action_known"
NEW = "action IN ('BUY', 'SELL', 'REDUCE', 'HOLD', 'NO_SIGNAL', 'BLOCKED') AND (action IN ('BUY', 'SELL', 'REDUCE') OR verdict = 'REJECT')"
OLD = "action IN ('BUY', 'SELL', 'REDUCE')"


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text(f"ALTER TABLE btrs.risk_decisions DROP CONSTRAINT IF EXISTS {NAME}"))
    bind.execute(sa.text(f"ALTER TABLE btrs.risk_decisions ADD CONSTRAINT {NAME} CHECK ({NEW})"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(
        sa.text("SELECT count(*) FROM btrs.risk_decisions WHERE action NOT IN ('BUY', 'SELL', 'REDUCE')")
    ).scalar()
    if rows:
        raise RuntimeError(f"{rows} risk decisions need revision 0012; delete them before downgrading")
    bind.execute(sa.text(f"ALTER TABLE btrs.risk_decisions DROP CONSTRAINT IF EXISTS {NAME}"))
    bind.execute(sa.text(f"ALTER TABLE btrs.risk_decisions ADD CONSTRAINT {NAME} CHECK ({OLD})"))
