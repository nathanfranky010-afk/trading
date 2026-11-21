"""Create the next block-range and month partitions, then grant the data roles.

PostgreSQL requires every unique key on a partitioned table to include the
partition key, so callers add partitions before inserting a new range.
"""

from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import Connection

BLOCK_WIDTH = 1_000_000
FORWARD_STEPS = 3

BLOCK_TABLES = (
    "extrinsics",
    "blockchain_events",
    "subnet_snapshots",
    "subnet_pool_snapshots",
    "alpha_price_history",
    "market_transactions",
    "wallet_balance_snapshots",
    "wallet_transactions",
    "wallet_stake_positions",
    "subnet_emissions",
)

MONTH_TABLES = (
    "market_candles",
    "capital_flows",
    "technical_indicators",
    "trading_features",
)


def block_partition_bounds(block_number: int) -> tuple[int, int]:
    if block_number < 0:
        raise ValueError("block_number must be >= 0")
    start = (block_number // BLOCK_WIDTH) * BLOCK_WIDTH
    return start, start + BLOCK_WIDTH


def upcoming_block_starts(anchor_block: int, count: int = FORWARD_STEPS) -> list[int]:
    start, _ = block_partition_bounds(anchor_block)
    return [start + index * BLOCK_WIDTH for index in range(count)]


def upcoming_month_starts(anchor: date, count: int = FORWARD_STEPS) -> list[date]:
    year, month = anchor.year, anchor.month
    starts: list[date] = []
    for index in range(count):
        absolute = year * 12 + (month - 1) + index
        starts.append(date(absolute // 12, absolute % 12 + 1, 1))
    return starts


def ensure_block_span(connection: Connection, first_block: int, end_exclusive: int) -> None:
    """Create every missing 1_000_000-block range in [first_block, end_exclusive).

    When all ranges exist nothing runs. Otherwise the DDL and grants hold a transaction lock,
    because concurrent GRANTs on one schema fail with "tuple concurrently updated".
    """
    if first_block < 0 or end_exclusive < first_block:
        raise ValueError("invalid block span")
    start, _ = block_partition_bounds(first_block)
    starts = []
    while start < end_exclusive:
        starts.append(start)
        start += BLOCK_WIDTH
    missing = [start for start in starts if not _block_partition_exists(connection, start)]
    if not missing:
        return
    _lock_ddl(connection)
    for start in missing:
        _create_block_partition(connection, start)
    grant_data_roles(connection)


def _block_partition_exists(connection: Connection, start: int) -> bool:
    names = [f"btis.{table}_b{start:010d}" for table in BLOCK_TABLES]
    found = connection.exec_driver_sql(
        "SELECT count(to_regclass(name)) FROM unnest(%s::text[]) AS name", (names,)
    ).scalar()
    return found == len(names)


def _lock_ddl(connection: Connection) -> None:
    from app.database.locks import lock_key

    connection.exec_driver_sql("SELECT pg_advisory_xact_lock(%s)", (lock_key("partition_ddl"),))


def ensure_upcoming_partitions(
    connection: Connection,
    *,
    anchor_block: int,
    anchor_time: datetime,
) -> None:
    """Create the anchor range plus the next two, and the anchor month plus the next two."""
    _lock_ddl(connection)
    for start in upcoming_block_starts(anchor_block):
        _create_block_partition(connection, start)
    moment = anchor_time if anchor_time.tzinfo else anchor_time.replace(tzinfo=timezone.utc)
    for month_start in upcoming_month_starts(moment.date()):
        _create_month_partition(connection, month_start)
    grant_data_roles(connection)


def grant_data_roles(connection: Connection) -> None:
    connection.exec_driver_sql("GRANT USAGE ON SCHEMA btis TO btis_writer, btis_reader")
    connection.exec_driver_sql(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA btis TO btis_writer"
    )
    connection.exec_driver_sql("GRANT SELECT ON ALL TABLES IN SCHEMA btis TO btis_reader")
    connection.exec_driver_sql(
        "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA btis TO btis_writer"
    )


def _create_block_partition(connection: Connection, start: int) -> None:
    end = start + BLOCK_WIDTH
    for table in BLOCK_TABLES:
        name = f"{table}_b{start:010d}"
        connection.exec_driver_sql(
            f"CREATE TABLE IF NOT EXISTS btis.{name} "
            f"PARTITION OF btis.{table} FOR VALUES FROM ({start}) TO ({end})"
        )


def _create_month_partition(connection: Connection, month_start: date) -> None:
    year, month = month_start.year, month_start.month
    if month == 12:
        end = date(year + 1, 1, 1)
    else:
        end = date(year, month + 1, 1)
    for table in MONTH_TABLES:
        name = f"{table}_{year:04d}{month:02d}"
        connection.exec_driver_sql(
            f"CREATE TABLE IF NOT EXISTS btis.{name} PARTITION OF btis.{table} "
            f"FOR VALUES FROM ('{month_start.isoformat()} 00:00:00+00') "
            f"TO ('{end.isoformat()} 00:00:00+00')"
        )
