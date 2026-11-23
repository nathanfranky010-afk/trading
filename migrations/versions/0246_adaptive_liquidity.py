"""Failed cost reading. A stored zero is not cost drift.

Revision ID: 0246_adaptive_liquidity
Revises: 0245_adaptive_correlation
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AdaptiveLiquidity

revision = "0246_adaptive_liquidity"
down_revision = "0245_adaptive_correlation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AdaptiveLiquidity.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.adaptive_liquidity TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.adaptive_liquidity TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.adaptive_liquidity_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.adaptive_liquidity")).scalar()
    if rows:
        raise RuntimeError(f"{rows} cost drift rows need revision 0246_adaptive_liquidity; delete them before downgrading")
    op.drop_table("adaptive_liquidity", schema="btbs")
