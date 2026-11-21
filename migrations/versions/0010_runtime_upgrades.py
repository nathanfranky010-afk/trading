"""Runtime upgrades seen in stored blocks: `btis.runtime_upgrades`.

Revision ID: 0010_runtime_upgrades
Revises: 0009_btbs_spec493
Create Date: 2026-11-21
"""

import sqlalchemy as sa
from alembic import op

from app.database.models import Base

revision = "0010_runtime_upgrades"
down_revision = "0009_btbs_spec493"
branch_labels = None
depends_on = None

TABLE = "btis.runtime_upgrades"


def upgrade() -> None:
    Base.metadata.tables[TABLE].create(op.get_bind(), checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text(f"SELECT count(*) FROM {TABLE}")).scalar()
    if rows:
        raise RuntimeError(f"{rows} runtime upgrade rows need revision 0010; delete them before downgrading")
    Base.metadata.tables[TABLE].drop(bind, checkfirst=True)
