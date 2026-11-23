"""An uncompared champion reading. No account is opened.

Revision ID: 0078_regime_comparisons
Revises: 0077_regime_walks
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import RegimeComparison

revision = "0078_regime_comparisons"
down_revision = "0077_regime_walks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    RegimeComparison.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.regime_comparisons TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.regime_comparisons TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.regime_comparisons_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.regime_comparisons")).scalar()
    if rows:
        raise RuntimeError(f"{rows} regime comparisons need revision 0078; delete them before downgrading")
    op.drop_table("regime_comparisons", schema="btbs")
