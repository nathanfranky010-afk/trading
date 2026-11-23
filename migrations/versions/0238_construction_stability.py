"""Unevaluated stability reading. The holdout is not searched.

Revision ID: 0238_construction_stability
Revises: 0237_construction_tails
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ConstructionStability

revision = "0238_construction_stability"
down_revision = "0237_construction_tails"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ConstructionStability.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.construction_stability TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.construction_stability TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.construction_stability_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.construction_stability")).scalar()
    if rows:
        raise RuntimeError(f"{rows} stability rows need revision 0238_construction_stability; delete them before downgrading")
    op.drop_table("construction_stability", schema="btbs")
