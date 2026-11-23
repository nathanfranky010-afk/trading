"""Unauthorized dataset certification. The dataset stays uncertified.

Revision ID: 0212_data_certifications
Revises: 0211_data_quality_metrics
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import DataCertification

revision = "0212_data_certifications"
down_revision = "0211_data_quality_metrics"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    DataCertification.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.data_certifications TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.data_certifications TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.data_certifications_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.data_certifications")).scalar()
    if rows:
        raise RuntimeError(f"{rows} dataset certification rows need revision 0212_data_certifications; delete them before downgrading")
    op.drop_table("data_certifications", schema="btbs")
