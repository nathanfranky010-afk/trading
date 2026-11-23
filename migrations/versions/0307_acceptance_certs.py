"""Unauthorized security certification. Security is not certified.

Revision ID: 0307_acceptance_certs
Revises: 0306_acceptance_remediation
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AcceptanceCertification

revision = "0307_acceptance_certs"
down_revision = "0306_acceptance_remediation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AcceptanceCertification.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.acceptance_certifications TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.acceptance_certifications TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.acceptance_certifications_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.acceptance_certifications")).scalar()
    if rows:
        raise RuntimeError(f"{rows} security certification rows need revision 0307_acceptance_certs; delete them before downgrading")
    op.drop_table("acceptance_certifications", schema="btbs")
