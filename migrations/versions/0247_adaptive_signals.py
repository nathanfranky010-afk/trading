"""Unevaluated signal reading. No distribution is stored.

Revision ID: 0247_adaptive_signals
Revises: 0246_adaptive_liquidity
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AdaptiveSignal

revision = "0247_adaptive_signals"
down_revision = "0246_adaptive_liquidity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AdaptiveSignal.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.adaptive_signals TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.adaptive_signals TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.adaptive_signals_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.adaptive_signals")).scalar()
    if rows:
        raise RuntimeError(f"{rows} signal drift rows need revision 0247_adaptive_signals; delete them before downgrading")
    op.drop_table("adaptive_signals", schema="btbs")
