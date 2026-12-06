"""Lifecycle index on the partitioned pool snapshot table.

PostgreSQL 14 has no skip scan, so `(lifecycle_id, block_number DESC)` has to
be probed once per lifecycle. `CREATE INDEX CONCURRENTLY` cannot run on the
parent. Each existing partition is indexed on its own, then the parent index
is attached. A later `PARTITION OF` copies that parent index.

The build takes `SHARE UPDATE EXCLUSIVE` on one partition at a time.
Inserts, updates, and deletes continue. Dropping the parent index takes
`ACCESS EXCLUSIVE` for the drop itself.
"""

from __future__ import annotations

import re

from sqlalchemy import Connection, text
from sqlalchemy.exc import ProgrammingError

SCHEMA = "btis"
TABLE = "subnet_pool_snapshots"
PARENT_INDEX = "ix_subnet_pool_snapshots_lifecycle_block"
_INDEX_COLUMNS = "(lifecycle_id, block_number DESC)"
_IDENT = re.compile(r"^[a-z_][a-z0-9_]*$")


def assert_not_production_database(name: str | None) -> None:
    """Refuse the production warehouse. A test database name is `btis_test`."""
    if name is not None and name.lower() == "btis":
        raise RuntimeError(
            "refusing to change subnet_pool_snapshots indexes on the production database btis"
        )


def ensure_pool_lifecycle_index(connection: Connection) -> None:
    """Create the lifecycle index on every current partition and attach it.

    The connection has to be outside a transaction. A second call leaves a
    valid index in place. An invalid index left by a failed concurrent build
    is dropped and built again.
    """
    for _attempt in range(5):
        for partition in _partitions(connection):
            _ensure_partition_index(connection, partition)
        _ensure_parent(connection)
        for partition in _partitions(connection):
            _attach_partition_index(connection, partition)
        if _parent_is_valid(connection):
            return
    missing = ", ".join(_partitions_missing(connection)) or "unknown"
    raise RuntimeError(f"subnet_pool_snapshots lifecycle index is not valid. Still missing: {missing}")


def drop_pool_lifecycle_index(connection: Connection) -> None:
    """Remove the lifecycle index.

    Unattached leftovers from a failed build are dropped concurrently.
    The parent drop also removes every attached partition index and holds
    ACCESS EXCLUSIVE until that statement finishes.
    """
    for name in _loose_child_indexes(connection):
        connection.execute(text(f"DROP INDEX CONCURRENTLY IF EXISTS {_qual(name)}"))
    if _index_state(connection, PARENT_INDEX) is not None:
        connection.execute(text(f"DROP INDEX IF EXISTS {_qual(PARENT_INDEX)}"))


def _ensure_parent(connection: Connection) -> None:
    if _index_state(connection, PARENT_INDEX) is not None:
        return
    connection.execute(text(f"CREATE INDEX {_quote(PARENT_INDEX)} ON ONLY {_qual(TABLE)} {_INDEX_COLUMNS}"))


def _ensure_partition_index(connection: Connection, partition: str) -> None:
    if _attached_to_parent(connection, partition):
        return
    name = _child_index_name(partition)
    state = _index_state(connection, name)
    if state is False:
        connection.execute(text(f"DROP INDEX CONCURRENTLY IF EXISTS {_qual(name)}"))
        state = None
    if state is True:
        return
    try:
        connection.execute(
            text(f"CREATE INDEX CONCURRENTLY {_quote(name)} ON {_qual(partition)} {_INDEX_COLUMNS}")
        )
    except ProgrammingError as exc:
        if "already exists" not in str(exc).lower():
            raise


def _attach_partition_index(connection: Connection, partition: str) -> None:
    if _index_state(connection, PARENT_INDEX) is None or _attached_to_parent(connection, partition):
        return
    name = _child_index_name(partition)
    if _index_state(connection, name) is not True:
        return
    connection.execute(
        text(f"ALTER INDEX {_qual(PARENT_INDEX)} ATTACH PARTITION {_qual(name)}")
    )


def _partitions(connection: Connection) -> list[str]:
    rows = connection.execute(
        text(
            """
            SELECT child.relname
            FROM pg_inherits AS link
            JOIN pg_class AS parent ON parent.oid = link.inhparent
            JOIN pg_class AS child ON child.oid = link.inhrelid
            JOIN pg_namespace AS ns ON ns.oid = parent.relnamespace
            WHERE ns.nspname = :schema
              AND parent.relname = :table
              AND child.relkind = 'r'
            ORDER BY child.relname
            """
        ),
        {"schema": SCHEMA, "table": TABLE},
    ).scalars()
    return [str(name) for name in rows]


def _partitions_missing(connection: Connection) -> list[str]:
    return [partition for partition in _partitions(connection) if not _attached_to_parent(connection, partition)]


def _attached_to_parent(connection: Connection, partition: str) -> bool:
    if _index_state(connection, PARENT_INDEX) is None:
        return False
    found = connection.execute(
        text(
            """
            SELECT 1
            FROM pg_index AS leaf
            JOIN pg_class AS idx ON idx.oid = leaf.indexrelid
            JOIN pg_class AS tbl ON tbl.oid = leaf.indrelid
            JOIN pg_namespace AS ns ON ns.oid = tbl.relnamespace
            JOIN pg_inherits AS link ON link.inhrelid = idx.oid
            WHERE ns.nspname = :schema
              AND tbl.relname = :partition
              AND link.inhparent = CAST(:parent AS regclass)
            """
        ),
        {"schema": SCHEMA, "partition": partition, "parent": f"{SCHEMA}.{PARENT_INDEX}"},
    ).first()
    return found is not None


def _parent_is_valid(connection: Connection) -> bool:
    return _index_state(connection, PARENT_INDEX) is True


def _index_state(connection: Connection, name: str) -> bool | None:
    """True when the index exists and is valid, False when it exists and is invalid."""
    row = connection.execute(
        text(
            """
            SELECT i.indisvalid
            FROM pg_class AS c
            JOIN pg_namespace AS n ON n.oid = c.relnamespace
            JOIN pg_index AS i ON i.indexrelid = c.oid
            WHERE n.nspname = :schema AND c.relname = :name
            """
        ),
        {"schema": SCHEMA, "name": name},
    ).scalar()
    if row is None:
        return None
    return bool(row)


def _loose_child_indexes(connection: Connection) -> list[str]:
    rows = connection.execute(
        text(
            """
            SELECT c.relname
            FROM pg_class AS c
            JOIN pg_namespace AS n ON n.oid = c.relnamespace
            WHERE n.nspname = :schema
              AND c.relkind = 'i'
              AND c.relname LIKE 'ix_pool_lifecycle_%'
              AND NOT EXISTS (
                  SELECT 1 FROM pg_inherits AS link WHERE link.inhrelid = c.oid
              )
            ORDER BY c.relname
            """
        ),
        {"schema": SCHEMA},
    ).scalars()
    return [str(name) for name in rows]


def _child_index_name(partition: str) -> str:
    prefix = f"{TABLE}_"
    if not partition.startswith(prefix):
        raise RuntimeError(f"unexpected pool snapshot partition {partition}")
    name = f"ix_pool_lifecycle_{partition[len(prefix):]}"
    if len(name) > 63:
        raise RuntimeError(f"index name too long for {partition}")
    _quote(name)
    return name


def _qual(name: str) -> str:
    return f"{_quote(SCHEMA)}.{_quote(name)}"


def _quote(name: str) -> str:
    if not _IDENT.fullmatch(name):
        raise RuntimeError(f"unexpected sql identifier {name!r}")
    return f'"{name}"'
