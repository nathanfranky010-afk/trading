"""Failed lineage reading. The hole stays uncertified.

Revision ID: 0270_integration_lineage
Revises: 0269_integration_contracts
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import IntegrationLineage

revision = "0270_integration_lineage"
down_revision = "0269_integration_contracts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    IntegrationLineage.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.integration_lineage TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.integration_lineage TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.integration_lineage_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.integration_lineage")).scalar()
    if rows:
        raise RuntimeError(f"{rows} lineage rows need revision 0270_integration_lineage; delete them before downgrading")
    op.drop_table("integration_lineage", schema="btbs")
