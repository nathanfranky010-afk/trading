"""Unauthorized data assurance. The dataset stays uncertified.

Revision ID: 0215_data_assurance
Revises: 0214_data_corruptions
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import DataAssurance

revision = "0215_data_assurance"
down_revision = "0214_data_corruptions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    DataAssurance.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.data_assurance TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.data_assurance TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.data_assurance_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.data_assurance")).scalar()
    if rows:
        raise RuntimeError(f"{rows} data assurance rows need revision 0215; delete them before downgrading")
    op.drop_table("data_assurance", schema="btbs")
