"""Uncontracted integration contract. No fingerprint is stored.

Revision ID: 0269_integration_contracts
Revises: 0268_research_cycle_assurance
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import IntegrationContract

revision = "0269_integration_contracts"
down_revision = "0268_research_cycle_assurance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    IntegrationContract.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.integration_contracts TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.integration_contracts TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.integration_contracts_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.integration_contracts")).scalar()
    if rows:
        raise RuntimeError(f"{rows} integration contract rows need revision 0269_integration_contracts; delete them before downgrading")
    op.drop_table("integration_contracts", schema="btbs")
