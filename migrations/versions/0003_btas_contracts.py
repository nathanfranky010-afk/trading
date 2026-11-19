"""BTAS research tables.

Revision ID: 0003_btas_contracts
Revises: 0002_unobserved_block_header
Create Date: 2026-11-19
"""

from alembic import op

from app.database.models import Base

revision = "0003_btas_contracts"
down_revision = "0002_unobserved_block_header"
branch_labels = None
depends_on = None

_BTAS_TABLES = {
    "market_overviews",
    "subnet_analysis_snapshots",
    "liquidity_estimates",
    "subnet_correlations",
    "market_regimes",
    "opportunity_scores",
    "score_components",
    "analysis_alerts",
}


def _tables() -> list:
    return [table for table in Base.metadata.sorted_tables if table.name in _BTAS_TABLES]


def upgrade() -> None:
    Base.metadata.create_all(op.get_bind(), tables=_tables())


def downgrade() -> None:
    Base.metadata.drop_all(op.get_bind(), tables=list(reversed(_tables())))
