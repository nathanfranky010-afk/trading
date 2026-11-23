"""An unevaluated predictive-risk reading. BTRS is not bypassed.

Revision ID: 0075_regime_predictive_risk
Revises: 0074_regime_suitability
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import RegimePredictiveRisk

revision = "0075_regime_predictive_risk"
down_revision = "0074_regime_suitability"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    RegimePredictiveRisk.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.regime_predictive_risk TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.regime_predictive_risk TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.regime_predictive_risk_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.regime_predictive_risk")).scalar()
    if rows:
        raise RuntimeError(f"{rows} predictive risk rows need revision 0075; delete them before downgrading")
    op.drop_table("regime_predictive_risk", schema="btbs")
