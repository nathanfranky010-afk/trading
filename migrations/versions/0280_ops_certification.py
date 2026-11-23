"""Unauthorized operations certification. Operations are not certified.

Revision ID: 0280_ops_certification
Revises: 0279_integration_releases
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import IntegrationCertification

revision = "0280_ops_certification"
down_revision = "0279_integration_releases"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    IntegrationCertification.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.integration_certifications TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.integration_certifications TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.integration_certifications_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.integration_certifications")).scalar()
    if rows:
        raise RuntimeError(f"{rows} operations certification rows need revision 0280_ops_certification; delete them before downgrading")
    op.drop_table("integration_certifications", schema="btbs")
