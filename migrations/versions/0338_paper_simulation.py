"""Store the paper simulation mode and run identity. Live execution stays off.

Revision ID: 0338_paper_simulation
Revises: 0337_runtime_decoder_status
Create Date: 2026-11-25
"""

import sqlalchemy as sa
from alembic import op

revision = "0338_paper_simulation"
down_revision = "0337_runtime_decoder_status"
branch_labels = None
depends_on = None

MODE = "mode IS NULL OR mode IN ('HISTORICAL_REPLAY', 'REALTIME_PAPER')"
RUN = "run_id IS NULL OR (length(btrim(run_id)) > 0 AND position('://' in run_id) = 0)"
PAIR = "(mode IS NULL AND run_id IS NULL) OR (mode IS NOT NULL AND run_id IS NOT NULL)"


def upgrade() -> None:
    bind = op.get_bind()
    for table in ("paper_accounts", "paper_orders"):
        bind.execute(sa.text(f"ALTER TABLE btps.{table} ADD COLUMN IF NOT EXISTS mode TEXT"))
        bind.execute(sa.text(f"ALTER TABLE btps.{table} ADD COLUMN IF NOT EXISTS run_id TEXT"))
        _check(bind, table, "mode_known", MODE)
        _check(bind, table, "run_id_plain", RUN)
        _check(bind, table, "mode_has_run", PAIR)


def downgrade() -> None:
    bind = op.get_bind()
    accounts = bind.execute(
        sa.text("SELECT count(*) FROM btps.paper_accounts WHERE mode IS NOT NULL OR run_id IS NOT NULL")
    ).scalar()
    orders = bind.execute(
        sa.text("SELECT count(*) FROM btps.paper_orders WHERE mode IS NOT NULL OR run_id IS NOT NULL")
    ).scalar()
    if accounts or orders:
        raise RuntimeError("paper simulation rows need revision 0338_paper_simulation; clear them before downgrading")
    for table in ("paper_orders", "paper_accounts"):
        for name in ("mode_known", "run_id_plain", "mode_has_run"):
            bind.execute(sa.text(f"ALTER TABLE btps.{table} DROP CONSTRAINT IF EXISTS ck_{table}_{name}"))
        bind.execute(sa.text(f"ALTER TABLE btps.{table} DROP COLUMN IF EXISTS run_id"))
        bind.execute(sa.text(f"ALTER TABLE btps.{table} DROP COLUMN IF EXISTS mode"))


def _check(bind, table: str, name: str, expression: str) -> None:
    constraint = f"ck_{table}_{name}"
    bind.execute(sa.text(f"ALTER TABLE btps.{table} DROP CONSTRAINT IF EXISTS {constraint}"))
    bind.execute(sa.text(f"ALTER TABLE btps.{table} ADD CONSTRAINT {constraint} CHECK ({expression})"))
