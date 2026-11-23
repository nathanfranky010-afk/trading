"""A rejected regime dataset. Missing labels are not filled.

Revision ID: 0069_regime_datasets
Revises: 0068_stress_promotions
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import RegimeDataset

revision = "0069_regime_datasets"
down_revision = "0068_stress_promotions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    RegimeDataset.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.regime_datasets TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.regime_datasets TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.regime_datasets_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.regime_datasets")).scalar()
    if rows:
        raise RuntimeError(f"{rows} regime datasets need revision 0069; delete them before downgrading")
    op.drop_table("regime_datasets", schema="btbs")
