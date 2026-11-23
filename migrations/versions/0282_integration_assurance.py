"""Unauthorized operations assurance. Operations are not certified.

Revision ID: 0282_integration_assurance
Revises: 0281_integration_stress
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import IntegrationAssurance

revision = "0282_integration_assurance"
down_revision = "0281_integration_stress"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    IntegrationAssurance.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.integration_assurance TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.integration_assurance TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.integration_assurance_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.integration_assurance")).scalar()
    if rows:
        raise RuntimeError(f"{rows} operations assurance rows need revision 0282; delete them before downgrading")
    op.drop_table("integration_assurance", schema="btbs")
