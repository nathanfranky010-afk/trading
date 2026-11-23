"""Failed security handover. A clear scan is not a certificate.

Revision ID: 0328_closure_security
Revises: 0327_closure_governance
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ClosureSecurity

revision = "0328_closure_security"
down_revision = "0327_closure_governance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ClosureSecurity.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.closure_security TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.closure_security TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.closure_security_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.closure_security")).scalar()
    if rows:
        raise RuntimeError(f"{rows} closure_security rows need revision 0328_closure_security; delete them before downgrading")
    op.drop_table("closure_security", schema="btbs")
