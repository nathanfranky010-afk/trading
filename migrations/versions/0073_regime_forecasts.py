"""An unevaluated regime forecast. No horizon is stored.

Revision ID: 0073_regime_forecasts
Revises: 0072_regime_transitions
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import RegimeForecast

revision = "0073_regime_forecasts"
down_revision = "0072_regime_transitions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    RegimeForecast.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.regime_forecasts TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.regime_forecasts TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.regime_forecasts_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.regime_forecasts")).scalar()
    if rows:
        raise RuntimeError(f"{rows} regime forecasts need revision 0073; delete them before downgrading")
    op.drop_table("regime_forecasts", schema="btbs")
