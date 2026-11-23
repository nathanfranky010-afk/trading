"""Unevaluated data security. Writer DML is recorded, not changed.

Revision ID: 0171_security_data
Revises: 0170_security_agents
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import SecurityData

revision = "0171_security_data"
down_revision = "0170_security_agents"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    SecurityData.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.security_data TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.security_data TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.security_data_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.security_data")).scalar()
    if rows:
        raise RuntimeError(f"{rows} security data rows need revision 0171; delete them before downgrading")
    op.drop_table("security_data", schema="btbs")
