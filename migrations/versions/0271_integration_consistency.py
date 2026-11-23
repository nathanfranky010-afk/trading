"""Unevaluated state consistency. No decision is joined.

Revision ID: 0271_integration_consistency
Revises: 0270_integration_lineage
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import IntegrationConsistency

revision = "0271_integration_consistency"
down_revision = "0270_integration_lineage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    IntegrationConsistency.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.integration_consistency TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.integration_consistency TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.integration_consistency_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.integration_consistency")).scalar()
    if rows:
        raise RuntimeError(f"{rows} consistency rows need revision 0271_integration_consistency; delete them before downgrading")
    op.drop_table("integration_consistency", schema="btbs")
