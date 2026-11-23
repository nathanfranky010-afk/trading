"""Operational reviews. A review does not change a strategy.

Revision ID: 0038_operational_reviews
Revises: 0037_certification_requirements
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import OperationalReview

revision = "0038_operational_reviews"
down_revision = "0037_certification_requirements"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    OperationalReview.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.operational_reviews TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.operational_reviews TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.operational_reviews_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.operational_reviews")).scalar()
    if rows:
        raise RuntimeError(f"{rows} operational reviews need revision 0038; delete them before downgrading")
    op.drop_table("operational_reviews", schema="btbs")
