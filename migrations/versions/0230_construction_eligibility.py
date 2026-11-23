"""Ineligible strategy set. No strategy is activated.

Revision ID: 0230_construction_eligibility
Revises: 0229_construction_contracts
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ConstructionEligibility

revision = "0230_construction_eligibility"
down_revision = "0229_construction_contracts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ConstructionEligibility.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.construction_eligibility TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.construction_eligibility TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.construction_eligibility_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.construction_eligibility")).scalar()
    if rows:
        raise RuntimeError(f"{rows} eligibility rows need revision 0230_construction_eligibility; delete them before downgrading")
    op.drop_table("construction_eligibility", schema="btbs")
