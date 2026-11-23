"""A preserved quality incident. No certification is restored.

Revision ID: 0139_qa_incidents
Revises: 0138_qa_lifecycles
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import QaIncident

revision = "0139_qa_incidents"
down_revision = "0138_qa_lifecycles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    QaIncident.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.qa_incidents TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.qa_incidents TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.qa_incidents_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.qa_incidents")).scalar()
    if rows:
        raise RuntimeError(f"{rows} quality incidents need revision 0139; delete them before downgrading")
    op.drop_table("qa_incidents", schema="btbs")
