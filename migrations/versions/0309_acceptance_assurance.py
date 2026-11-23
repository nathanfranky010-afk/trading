"""Unauthorized security assurance. Security is not certified.

Revision ID: 0309_acceptance_assurance
Revises: 0308_acceptance_recert
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AcceptanceAssurance

revision = "0309_acceptance_assurance"
down_revision = "0308_acceptance_recert"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AcceptanceAssurance.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.acceptance_assurance TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.acceptance_assurance TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.acceptance_assurance_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.acceptance_assurance")).scalar()
    if rows:
        raise RuntimeError(f"{rows} security assurance rows need revision 0309; delete them before downgrading")
    op.drop_table("acceptance_assurance", schema="btbs")
