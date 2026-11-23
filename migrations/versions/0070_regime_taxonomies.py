"""An unapplied regime taxonomy. No label is added.

Revision ID: 0070_regime_taxonomies
Revises: 0069_regime_datasets
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import RegimeTaxonomy

revision = "0070_regime_taxonomies"
down_revision = "0069_regime_datasets"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    RegimeTaxonomy.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.regime_taxonomies TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.regime_taxonomies TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.regime_taxonomies_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.regime_taxonomies")).scalar()
    if rows:
        raise RuntimeError(f"{rows} regime taxonomies need revision 0070; delete them before downgrading")
    op.drop_table("regime_taxonomies", schema="btbs")
