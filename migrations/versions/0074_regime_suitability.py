"""An insufficient suitability reading. Run 82 is not copied.

Revision ID: 0074_regime_suitability
Revises: 0073_regime_forecasts
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import RegimeSuitability

revision = "0074_regime_suitability"
down_revision = "0073_regime_forecasts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    RegimeSuitability.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.regime_suitability TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.regime_suitability TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.regime_suitability_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.regime_suitability")).scalar()
    if rows:
        raise RuntimeError(f"{rows} regime suitability rows need revision 0074; delete them before downgrading")
    op.drop_table("regime_suitability", schema="btbs")
