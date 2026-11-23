"""Failed replay reading. No replay is executed.

Revision ID: 0273_integration_replays
Revises: 0272_integration_ledgers
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import IntegrationReplay

revision = "0273_integration_replays"
down_revision = "0272_integration_ledgers"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    IntegrationReplay.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.integration_replays TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.integration_replays TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.integration_replays_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.integration_replays")).scalar()
    if rows:
        raise RuntimeError(f"{rows} replay rows need revision 0273_integration_replays; delete them before downgrading")
    op.drop_table("integration_replays", schema="btbs")
