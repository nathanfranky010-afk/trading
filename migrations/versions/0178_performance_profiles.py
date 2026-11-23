"""Unevaluated profiles. No fixture block is fabricated.

Revision ID: 0178_performance_profiles
Revises: 0177_performance_requirements
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PerformanceProfile

revision = "0178_performance_profiles"
down_revision = "0177_performance_requirements"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PerformanceProfile.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.performance_profiles TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.performance_profiles TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.performance_profiles_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.performance_profiles")).scalar()
    if rows:
        raise RuntimeError(f"{rows} performance profile rows need revision 0178; delete them before downgrading")
    op.drop_table("performance_profiles", schema="btbs")
