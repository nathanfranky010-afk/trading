"""Initial btis schema.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-11-19
"""

from datetime import datetime, timezone

import sqlalchemy as sa
from alembic import op

from app.database.models import Base
from app.database.partitions import ensure_block_span, ensure_upcoming_partitions

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None

# Tables this revision created. Later models stay out of this create_all.
_ORIGINAL_TABLES = {
    "blocks",
    "extrinsics",
    "blockchain_events",
    "subnet_lifecycles",
    "subnets",
    "subnet_metadata_history",
    "subnet_snapshots",
    "subnet_pool_snapshots",
    "alpha_price_history",
    "tao_price_history",
    "market_transactions",
    "market_candles",
    "wallet_addresses",
    "wallet_balance_snapshots",
    "wallet_transactions",
    "wallet_stake_positions",
    "capital_flows",
    "subnet_emissions",
    "technical_indicators",
    "whale_events",
    "market_anomalies",
    "trading_features",
    "collection_checkpoints",
    "collection_jobs",
    "data_quality_reports",
    "data_quality_issues",
    "system_health",
}

# Finalized height observed on 2026-11-19 was 9_541_273. Cover that span and
# the following ranges. The helper adds later ranges three at a time.
CHAIN_END_EXCLUSIVE = 13_000_000
ANCHOR_BLOCK = 9_541_273
ANCHOR_TIME = datetime(2026, 11, 19, tzinfo=timezone.utc)


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text("CREATE SCHEMA IF NOT EXISTS btis"))
    bind.execute(sa.text("REVOKE ALL ON SCHEMA btis FROM PUBLIC"))
    bind.execute(sa.text("GRANT ALL ON SCHEMA btis TO btis_migrate"))
    bind.execute(
        sa.text(
            "ALTER DEFAULT PRIVILEGES FOR ROLE btis_migrate IN SCHEMA btis "
            "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO btis_writer"
        )
    )
    bind.execute(
        sa.text(
            "ALTER DEFAULT PRIVILEGES FOR ROLE btis_migrate IN SCHEMA btis "
            "GRANT SELECT ON TABLES TO btis_reader"
        )
    )
    bind.execute(
        sa.text(
            "ALTER DEFAULT PRIVILEGES FOR ROLE btis_migrate IN SCHEMA btis "
            "GRANT USAGE, SELECT ON SEQUENCES TO btis_writer"
        )
    )
    original = [
        table
        for table in Base.metadata.sorted_tables
        if table.name in _ORIGINAL_TABLES
    ]
    Base.metadata.create_all(bind, tables=original)
    ensure_block_span(bind, 0, CHAIN_END_EXCLUSIVE)
    ensure_upcoming_partitions(bind, anchor_block=ANCHOR_BLOCK, anchor_time=ANCHOR_TIME)


def downgrade() -> None:
    op.execute(sa.text("DROP SCHEMA IF EXISTS btis CASCADE"))
