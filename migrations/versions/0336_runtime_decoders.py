"""Automatic runtime decisions. A compatible row uses the seeded decoder.

Revision ID: 0336_runtime_decoders
Revises: 0335_closure_decision
Create Date: 2026-11-24
"""

import sqlalchemy as sa
from alembic import op

from app.database.models.schema import RuntimeDecoder

revision = "0336_runtime_decoders"
down_revision = "0335_closure_decision"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    RuntimeDecoder.__table__.create(bind)
    bind.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON btis.runtime_decoders TO btis_writer"))
    bind.execute(sa.text("GRANT SELECT ON btis.runtime_decoders TO btis_reader"))


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT count(*) FROM btis.runtime_decoders")).scalar()
    if rows:
        raise RuntimeError(f"{rows} runtime_decoders rows need revision 0336_runtime_decoders; delete them before downgrading")
    op.drop_table("runtime_decoders", schema="btis")
