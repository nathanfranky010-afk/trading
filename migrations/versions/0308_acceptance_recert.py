"""Unknown security recertification. No renewal is issued.

Revision ID: 0308_acceptance_recert
Revises: 0307_acceptance_certs
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import AcceptanceRecertification

revision = "0308_acceptance_recert"
down_revision = "0307_acceptance_certs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    AcceptanceRecertification.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.acceptance_recertification TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.acceptance_recertification TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.acceptance_recertification_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.acceptance_recertification")).scalar()
    if rows:
        raise RuntimeError(f"{rows} recertification rows need revision 0308; delete them before downgrading")
    op.drop_table("acceptance_recertification", schema="btbs")
