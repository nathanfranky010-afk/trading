"""Indicator version and the block that closed the bucket.

Revision ID: 0344_indicator_version
Revises: 0343_btss_lineage
Create Date: 2026-11-28
"""

import sqlalchemy as sa
from alembic import op

revision = "0344_indicator_version"
down_revision = "0343_btss_lineage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(sa.text("ALTER TABLE btis.technical_indicators ADD COLUMN IF NOT EXISTS method_version TEXT"))
    op.execute(sa.text("ALTER TABLE btis.technical_indicators ADD COLUMN IF NOT EXISTS as_of_block BIGINT"))


def downgrade() -> None:
    op.execute(sa.text("ALTER TABLE btis.technical_indicators DROP COLUMN IF EXISTS as_of_block"))
    op.execute(sa.text("ALTER TABLE btis.technical_indicators DROP COLUMN IF EXISTS method_version"))
