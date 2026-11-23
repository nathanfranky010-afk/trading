"""Certification renewal. An empty expiry does not become a pass.

Revision ID: 0039_certification_renewals
Revises: 0038_operational_reviews
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import CertificationRenewal

revision = "0039_certification_renewals"
down_revision = "0038_operational_reviews"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    CertificationRenewal.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.certification_renewals TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.certification_renewals TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.certification_renewals_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.certification_renewals")).scalar()
    if rows:
        raise RuntimeError(f"{rows} certification renewals need revision 0039; delete them before downgrading")
    op.drop_table("certification_renewals", schema="btbs")
