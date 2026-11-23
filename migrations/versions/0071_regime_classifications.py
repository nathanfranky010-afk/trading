"""An unapplied regime classification. Confidence stays empty.

Revision ID: 0071_regime_classifications
Revises: 0070_regime_taxonomies
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import RegimeClassification

revision = "0071_regime_classifications"
down_revision = "0070_regime_taxonomies"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    RegimeClassification.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.regime_classifications TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.regime_classifications TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.regime_classifications_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.regime_classifications")).scalar()
    if rows:
        raise RuntimeError(f"{rows} regime classifications need revision 0071; delete them before downgrading")
    op.drop_table("regime_classifications", schema="btbs")
