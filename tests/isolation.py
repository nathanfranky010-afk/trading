"""PostgreSQL test isolation: private schemas or rollback-only legacy fixtures."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from uuid import uuid4

from sqlalchemy import MetaData, create_engine, func, select
from sqlalchemy.engine import Connection, Engine, make_url
from sqlalchemy.schema import CreateSchema, DropSchema

from app.database.research_guard import assert_migration_database


@contextmanager
def isolated_schemas(url: str, metadata: Sequence[MetaData]) -> Iterator[tuple[Engine, dict[str, str]]]:
    """Create private model schemas on a guarded test DB; never drop pre-existing schemas."""
    assert_migration_database(make_url(url).database)
    prefix = "fixture_" + uuid4().hex[:16]
    schemas = {item.schema: f"{prefix}_{item.schema}" for item in metadata}
    db = create_engine(url)
    isolated = db.execution_options(schema_translate_map=schemas)
    try:
        with isolated.begin() as connection:
            assert_migration_database(connection.scalar(select(func.current_database())))
            for schema in schemas.values():
                connection.execute(CreateSchema(schema))
            for item in metadata:
                item.create_all(connection)
        try:
            yield isolated, schemas
        finally:
            with db.begin() as connection:
                for schema in reversed(schemas.values()):
                    connection.execute(DropSchema(schema, cascade=True))
    finally:
        db.dispose()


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
    "runtime_upgrades",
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


SIMULATIONS = (
    "DELETE FROM btbs.backtest_fills",
    "DELETE FROM btbs.backtest_ledger_entries",
    "DELETE FROM btbs.backtest_orders",
    "DELETE FROM btbs.backtest_positions",
    "DELETE FROM btbs.backtest_equity_points",
    "DELETE FROM btbs.backtest_metrics",
    "DELETE FROM btbs.backtest_warnings",
    "DELETE FROM btbs.backtest_data_manifests",
    "DELETE FROM btbs.backtest_strategy_versions",
    "DELETE FROM btbs.backtest_validation_folds",
    "DELETE FROM btbs.backtest_optimization_trials",
    "DELETE FROM btbs.backtest_artifacts",
    "DELETE FROM btbs.backtest_runs",
    "DELETE FROM btis.liquidity_estimates",
)


def hide_committed(connection: Connection, *, blocks: bool = False, analytics: bool = False, simulations: bool = False) -> None:
    """Move committed lifecycles off the netuids and registrations that tests insert.

    `blocks=True` also removes committed chain rows, for tests that rewind above their own heights.
    `analytics=True` removes committed pass output, for tests that count whole tables.
    `simulations=True` removes committed BTBS runs and stored quotes.
    """
    if simulations:
        for statement in SIMULATIONS:
            connection.exec_driver_sql(statement)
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
