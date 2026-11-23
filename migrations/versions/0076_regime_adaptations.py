"""A refused regime adaptation. Exposure is not increased.

Revision ID: 0076_regime_adaptations
Revises: 0075_regime_predictive_risk
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import RegimeAdaptation

revision = "0076_regime_adaptations"
down_revision = "0075_regime_predictive_risk"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    RegimeAdaptation.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.regime_adaptations TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.regime_adaptations TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.regime_adaptations_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.regime_adaptations")).scalar()
    if rows:
        raise RuntimeError(f"{rows} regime adaptations need revision 0076; delete them before downgrading")
    op.drop_table("regime_adaptations", schema="btbs")
