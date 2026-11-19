"""Allow a block whose parent, spec, or counts were not observed.

Revision ID: 0002_unobserved_block_header
Revises: 0001_initial_schema
Create Date: 2026-11-19
"""

import sqlalchemy as sa
from alembic import op

revision = "0002_unobserved_block_header"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None

_COLUMNS = ("parent_hash", "spec_version", "extrinsic_count", "event_count")


def upgrade() -> None:
    for column in _COLUMNS:
        op.alter_column("blocks", column, nullable=True, schema="btis")


def downgrade() -> None:
    for column in _COLUMNS:
        op.alter_column(
            "blocks",
            column,
            nullable=False,
            schema="btis",
            existing_type=sa.Text() if column == "parent_hash" else sa.Integer(),
        )
