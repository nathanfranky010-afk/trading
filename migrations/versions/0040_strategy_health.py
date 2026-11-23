"""Strategy health from an empty journal. A stored loss is not drift.

Revision ID: 0040_strategy_health
Revises: 0039_certification_renewals
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import StrategyHealth

revision = "0040_strategy_health"
down_revision = "0039_certification_renewals"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    StrategyHealth.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.strategy_health TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.strategy_health TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.strategy_health_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.strategy_health")).scalar()
    if rows:
        raise RuntimeError(f"{rows} strategy health rows need revision 0040; delete them before downgrading")
    op.drop_table("strategy_health", schema="btbs")
