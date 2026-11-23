"""Unknown telemetry. Missing measurements stay empty.

Revision ID: 0141_telemetry_contracts
Revises: 0140_qa_governance
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import TelemetryContract

revision = "0141_telemetry_contracts"
down_revision = "0140_qa_governance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    TelemetryContract.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.telemetry_contracts TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.telemetry_contracts TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.telemetry_contracts_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.telemetry_contracts")).scalar()
    if rows:
        raise RuntimeError(f"{rows} telemetry contracts need revision 0141; delete them before downgrading")
    op.drop_table("telemetry_contracts", schema="btbs")
