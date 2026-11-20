"""Hide committed btis_test rows inside a test transaction. The caller rolls the transaction back."""

from __future__ import annotations

from sqlalchemy.engine import Connection


BLOCK_CHILDREN = (
    "whale_events",
    "market_transactions",
    "wallet_transactions",
    "wallet_stake_positions",
    "wallet_balance_snapshots",
    "alpha_price_history",
    "subnet_emissions",
    "subnet_metadata_history",
    "subnet_snapshots",
    "subnet_pool_snapshots",
    "blockchain_events",
    "extrinsics",
    "blocks",
)


ANALYTICS = (
    "market_anomalies",
    "capital_flows",
    "market_candles",
    "whale_events",
    "market_transactions",
    "data_quality_issues",
    "market_overviews",
    "system_health",
)


def hide_committed(connection: Connection, *, blocks: bool = False, analytics: bool = False) -> None:
    """Move committed lifecycles off the netuids and registrations that tests insert.

    `blocks=True` also removes committed chain rows, for tests that rewind above their own heights.
    `analytics=True` removes committed pass output, for tests that count whole tables.
    """
    if analytics:
        for table in ANALYTICS:
            connection.exec_driver_sql(f"DELETE FROM btis.{table}")
    if blocks:
        for table in BLOCK_CHILDREN:
            connection.exec_driver_sql(f"DELETE FROM btis.{table}")
    connection.exec_driver_sql("DELETE FROM btis.subnets")
    connection.exec_driver_sql(
        "UPDATE btis.subnet_lifecycles SET netuid = netuid + 1000000, "
        "ended_block = COALESCE(ended_block, first_seen_block), end_reason = COALESCE(end_reason, 'test_isolation')"
    )
    connection.exec_driver_sql("DELETE FROM btis.collection_checkpoints")
