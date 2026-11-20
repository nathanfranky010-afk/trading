"""Correlation gate evidence: `btis.subnet_correlations.evidence` JSONB.

0003 creates BTAS tables from the current models, so a database built from base already has the column.
IF NOT EXISTS keeps this revision a no-op there.

Revision ID: 0007_correlation_evidence
Revises: 0006_auth_schema
Create Date: 2026-11-20
"""

import sqlalchemy as sa
from alembic import op

revision = "0007_correlation_evidence"
down_revision = "0006_auth_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.get_bind().execute(sa.text("ALTER TABLE btis.subnet_correlations ADD COLUMN IF NOT EXISTS evidence JSONB"))


def downgrade() -> None:
    op.get_bind().execute(sa.text("ALTER TABLE btis.subnet_correlations DROP COLUMN IF EXISTS evidence"))
