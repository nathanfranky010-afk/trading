"""Unauthorized remediation. The finding stays open.

Revision ID: 0306_acceptance_remediation
Revises: 0305_acceptance_adversarial
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AcceptanceRemediation

revision = "0306_acceptance_remediation"
down_revision = "0305_acceptance_adversarial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AcceptanceRemediation.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.acceptance_remediation TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.acceptance_remediation TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.acceptance_remediation_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.acceptance_remediation")).scalar()
    if rows:
        raise RuntimeError(f"{rows} remediation rows need revision 0306_acceptance_remediation; delete them before downgrading")
    op.drop_table("acceptance_remediation", schema="btbs")
