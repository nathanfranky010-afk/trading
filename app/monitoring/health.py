"""Health samples. A failed database ping is recorded on the sample."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database.models import SystemHealth

DISK_FREE_FLOOR_BYTES = 20 * 1024**3


@dataclass(frozen=True)
class HealthSample:
    database_ok: bool
    consecutive_failures: int
    last_error: str | None
    alert: bool


def probe_database(url: str) -> tuple[bool, str | None]:
    """Return whether `SELECT 1` succeeds. The error text is the exception class only."""
    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("SELECT 1")
        return True, None
    except Exception as exc:
        return False, type(exc).__name__
    finally:
        engine.dispose()


def next_sample(previous_failures: int, ping_ok: bool, error: str | None) -> HealthSample:
    """Flip `database_ok` as soon as a ping fails. Alert on the second consecutive failure."""
    if ping_ok:
        return HealthSample(True, 0, None, False)
    failures = previous_failures + 1
    return HealthSample(False, failures, error, failures >= 2)


def disk_space_low(free_bytes: int) -> bool:
    return free_bytes < DISK_FREE_FLOOR_BYTES


def write_sample(
    session: Session,
    sample: HealthSample,
    *,
    process: str,
    sampled_at: datetime | None = None,
    disk_free_bytes: int | None = None,
) -> SystemHealth:
    row = SystemHealth(
        process=process,
        sampled_at=sampled_at or datetime.now(timezone.utc),
        database_ok=sample.database_ok,
        last_error=sample.last_error,
        disk_free_bytes=disk_free_bytes,
    )
    session.add(row)
    session.flush()
    return row


def main() -> int:
    """Probe the configured database and record one sample when the probe succeeds."""
    import os
    import sys

    url = os.environ.get("BTIS_DATABASE_URL", "").strip()
    if not url:
        print("BTIS_DATABASE_URL is not set", file=sys.stderr)
        return 1
    ok, error = probe_database(url)
    if not ok:
        print(error or "database_probe_failed", file=sys.stderr)
        return 1
    engine = create_engine(url)
    try:
        with Session(engine) as session:
            write_sample(session, next_sample(0, True, None), process="live")
            session.commit()
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
