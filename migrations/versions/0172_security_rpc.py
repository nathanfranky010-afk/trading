"""Failed RPC trust. The measured gap stays visible.

Revision ID: 0172_security_rpc
Revises: 0171_security_data
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import SecurityRpc

revision = "0172_security_rpc"
down_revision = "0171_security_data"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    SecurityRpc.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.security_rpc TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.security_rpc TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.security_rpc_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.security_rpc")).scalar()
    if rows:
        raise RuntimeError(f"{rows} security rpc rows need revision 0172; delete them before downgrading")
    op.drop_table("security_rpc", schema="btbs")
