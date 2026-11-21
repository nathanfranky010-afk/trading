"""Session-level PostgreSQL advisory locks: one process per role and database."""

from __future__ import annotations

import zlib
from contextlib import contextmanager
from typing import Iterator

from sqlalchemy.engine import Connection, Engine

from app.core.errors import LockHeld

NAMESPACE = 0x4254  # "BT"


def lock_key(name: str) -> int:
    return (NAMESPACE << 32) | zlib.crc32(name.encode("utf-8"))


@contextmanager
def role_lock(engine: Engine, name: str) -> Iterator[Connection]:
    """Hold `name` for the life of the block. A second holder raises LockHeld at once."""
    connection = engine.connect()
    try:
        held = connection.exec_driver_sql("SELECT pg_try_advisory_lock(%s)", (lock_key(name),)).scalar()
        connection.commit()
        if not held:
            raise LockHeld(f"another process holds the {name} lock")
        try:
            yield connection
        finally:
            connection.exec_driver_sql("SELECT pg_advisory_unlock(%s)", (lock_key(name),))
            connection.commit()
    finally:
        connection.close()
