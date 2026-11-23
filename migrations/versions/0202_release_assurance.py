"""Unauthorized release assurance. Live trading stays unauthorized.

Revision ID: 0202_release_assurance
Revises: 0201_release_simulations
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ReleaseAssurance

revision = "0202_release_assurance"
down_revision = "0201_release_simulations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ReleaseAssurance.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.release_assurance TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.release_assurance TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.release_assurance_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.release_assurance")).scalar()
    if rows:
        raise RuntimeError(f"{rows} release assurance rows need revision 0202; delete them before downgrading")
    op.drop_table("release_assurance", schema="btbs")
