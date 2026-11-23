"""Unrun integration stress test. A clear scan is not an integration stress test.

Revision ID: 0281_integration_stress
Revises: 0280_ops_certification
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import IntegrationStress

revision = "0281_integration_stress"
down_revision = "0280_ops_certification"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    IntegrationStress.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.integration_stress TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.integration_stress TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.integration_stress_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.integration_stress")).scalar()
    if rows:
        raise RuntimeError(f"{rows} integration stress rows need revision 0281; delete them before downgrading")
    op.drop_table("integration_stress", schema="btbs")
