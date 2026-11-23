"""An unobserved regime transition. No hysteresis length is stored.

Revision ID: 0072_regime_transitions
Revises: 0071_regime_classifications
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import RegimeTransition

revision = "0072_regime_transitions"
down_revision = "0071_regime_classifications"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    RegimeTransition.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.regime_transitions TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.regime_transitions TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.regime_transitions_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.regime_transitions")).scalar()
    if rows:
        raise RuntimeError(f"{rows} regime transitions need revision 0072; delete them before downgrading")
    op.drop_table("regime_transitions", schema="btbs")
