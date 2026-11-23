"""An unavailable rollback. Nothing is restored.

Revision ID: 0044_operational_rollbacks
Revises: 0043_promotion_requests
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import OperationalRollback

revision = "0044_operational_rollbacks"
down_revision = "0043_promotion_requests"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    OperationalRollback.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.operational_rollbacks TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.operational_rollbacks TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.operational_rollbacks_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.operational_rollbacks")).scalar()
    if rows:
        raise RuntimeError(f"{rows} operational rollbacks need revision 0044; delete them before downgrading")
    op.drop_table("operational_rollbacks", schema="btbs")
