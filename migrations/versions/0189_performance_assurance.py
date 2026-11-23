"""Unauthorized performance assurance. Live trading stays unauthorized.

Revision ID: 0189_performance_assurance
Revises: 0188_performance_loads
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PerformanceAssurance

revision = "0189_performance_assurance"
down_revision = "0188_performance_loads"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PerformanceAssurance.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.performance_assurance TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.performance_assurance TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.performance_assurance_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.performance_assurance")).scalar()
    if rows:
        raise RuntimeError(f"{rows} performance assurance rows need revision 0189; delete them before downgrading")
    op.drop_table("performance_assurance", schema="btbs")
