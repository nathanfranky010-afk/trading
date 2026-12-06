"""Index pool snapshots by lifecycle and block.

Revision ID: 0349_pool_lifecycle_index
Revises: 0348_setup_flow
Create Date: 2026-12-06

Each existing partition is indexed with CREATE INDEX CONCURRENTLY, then the
parent index is attached. Inserts are not blocked for the build. A partition
created later with PARTITION OF inherits the parent index. ANALYZE follows
the build. The migration refuses database name btis. execution_enabled is
unchanged.

Downgrade drops the parent index. That statement takes ACCESS EXCLUSIVE until
the index files are removed.
"""

import sqlalchemy as sa
from alembic import op

from app.database.pool_index import (
    assert_not_production_database,
    drop_pool_lifecycle_index,
    ensure_pool_lifecycle_index,
)

revision = "0349_pool_lifecycle_index"
down_revision = "0348_setup_flow"
branch_labels = None
depends_on = None


def upgrade() -> None:
    _refuse_current_database()
    with op.get_context().autocommit_block():
        bind = op.get_bind()
        bind.execute(sa.text("SET statement_timeout = 0"))
        ensure_pool_lifecycle_index(bind)
        bind.execute(sa.text("ANALYZE btis.subnet_pool_snapshots"))


def downgrade() -> None:
    _refuse_current_database()
    with op.get_context().autocommit_block():
        bind = op.get_bind()
        bind.execute(sa.text("SET statement_timeout = 0"))
        drop_pool_lifecycle_index(bind)


def _refuse_current_database() -> None:
    name = op.get_bind().execute(sa.text("SELECT current_database()")).scalar()
    assert_not_production_database(None if name is None else str(name))
