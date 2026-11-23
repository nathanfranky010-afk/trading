"""Unevaluated boundary reading. A clear scan is not a certificate.

Revision ID: 0303_acceptance_boundary
Revises: 0302_acceptance_supply
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AcceptanceBoundary

revision = "0303_acceptance_boundary"
down_revision = "0302_acceptance_supply"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AcceptanceBoundary.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.acceptance_boundary TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.acceptance_boundary TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.acceptance_boundary_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.acceptance_boundary")).scalar()
    if rows:
        raise RuntimeError(f"{rows} boundary rows need revision 0303_acceptance_boundary; delete them before downgrading")
    op.drop_table("acceptance_boundary", schema="btbs")
