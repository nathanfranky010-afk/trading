"""Unevaluated performance requirements. New objectives stay empty.

Revision ID: 0177_performance_requirements
Revises: 0176_security_assurance
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import PerformanceRequirement

revision = "0177_performance_requirements"
down_revision = "0176_security_assurance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    PerformanceRequirement.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.performance_requirements TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.performance_requirements TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.performance_requirements_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.performance_requirements")).scalar()
    if rows:
        raise RuntimeError(f"{rows} performance requirement rows need revision 0177; delete them before downgrading")
    op.drop_table("performance_requirements", schema="btbs")
