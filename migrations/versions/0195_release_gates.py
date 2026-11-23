"""Failed release gates. Critical evidence is missing.

Revision ID: 0195_release_gates
Revises: 0194_release_migrations
Create Date: 2026-11-23
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.btbs import ReleaseGate

revision = "0195_release_gates"
down_revision = "0194_release_migrations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    ReleaseGate.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btbs.release_gates TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btbs.release_gates TO btis_reader"))
    bind.execute(sa.text("GRANT USAGE, SELECT ON SEQUENCE btbs.release_gates_id_seq TO btis_writer"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btbs.release_gates")).scalar()
    if rows:
        raise RuntimeError(f"{rows} release gate rows need revision 0195_release_gates; delete them before downgrading")
    op.drop_table("release_gates", schema="btbs")
