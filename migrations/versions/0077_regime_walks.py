"""An unscored walk-forward reading. The holdout is not searched.

Revision ID: 0077_regime_walks
Revises: 0076_regime_adaptations
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import RegimeWalk

revision = "0077_regime_walks"
down_revision = "0076_regime_adaptations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    RegimeWalk.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.regime_walks TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.regime_walks TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.regime_walks_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.regime_walks")).scalar()
    if rows:
        raise RuntimeError(f"{rows} regime walks need revision 0077; delete them before downgrading")
    op.drop_table("regime_walks", schema="btbs")
