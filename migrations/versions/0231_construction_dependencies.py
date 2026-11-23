"""Unevaluated dependency reading. No covariance is estimated.

Revision ID: 0231_construction_dependencies
Revises: 0230_construction_eligibility
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ConstructionDependency

revision = "0231_construction_dependencies"
down_revision = "0230_construction_eligibility"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ConstructionDependency.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.construction_dependencies TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.construction_dependencies TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.construction_dependencies_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.construction_dependencies")).scalar()
    if rows:
        raise RuntimeError(f"{rows} dependency rows need revision 0231_construction_dependencies; delete them before downgrading")
    op.drop_table("construction_dependencies", schema="btbs")
