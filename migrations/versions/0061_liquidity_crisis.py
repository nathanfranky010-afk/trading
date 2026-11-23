"""An unapplied liquidity-crisis reading. A stored impact of zero is not an exit cost.

Revision ID: 0061_liquidity_crisis
Revises: 0060_stress_scenarios
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import LiquidityCrisis

revision = "0061_liquidity_crisis"
down_revision = "0060_stress_scenarios"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    LiquidityCrisis.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.liquidity_crisis TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.liquidity_crisis TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.liquidity_crisis_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.liquidity_crisis")).scalar()
    if rows:
        raise RuntimeError(f"{rows} liquidity crisis rows need revision 0061; delete them before downgrading")
    op.drop_table("liquidity_crisis", schema="btbs")
