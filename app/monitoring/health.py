"""Health samples. A failed database ping is recorded on the sample."""

from __future__ import annotations

import logging
import shutil
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.database.models import CollectionCheckpoint, CollectionJob, SystemHealth

LIVE_STREAM = "live_blocks"

DISK_FREE_FLOOR_BYTES = 20 * 1024**3


@dataclass(frozen=True)
class HealthSample:
    database_ok: bool
    consecutive_failures: int
    last_error: str | None
    alert: bool


def probe_database(url: str) -> tuple[bool, str | None]:
    """Return whether `SELECT 1` succeeds. The error text is the exception class only."""
    engine = create_engine(url, poolclass=NullPool, connect_args={"connect_timeout": 5})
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


HEARTBEAT_STALE = timedelta(seconds=90)
CHECKPOINT_STALL = timedelta(minutes=3)
LAG_ALERT_BLOCKS = 10
EXIT_ALERT = 1


@dataclass(frozen=True)
class Alert:
    name: str
    detail: str


def evaluate(session: Session, *, now: datetime, disk_free_bytes: int | None) -> list[Alert]:
    """Alerts from stored state only. The monitor does not open the chain."""
    alerts: list[Alert] = []
    beat = session.scalars(
        select(SystemHealth).where(SystemHealth.process == "live").order_by(SystemHealth.sampled_at.desc()).limit(1)
    ).first()
    if beat is None:
        alerts.append(Alert("live_heartbeat_missing", "no live heartbeat is stored"))
    else:
        age = now - beat.sampled_at
        if age > HEARTBEAT_STALE:
            alerts.append(Alert("live_heartbeat_stale", f"last live heartbeat {int(age.total_seconds())} s ago"))
        if beat.chain_connected is False:
            alerts.append(Alert("chain_disconnected", "the live collector reported no chain connection"))
        if beat.lag_blocks is not None and beat.lag_blocks > LAG_ALERT_BLOCKS:
            alerts.append(Alert("lag", f"{beat.lag_blocks} blocks behind the finalized head"))
        if beat.last_error and beat.last_error.startswith("RuntimeUnsupported"):
            alerts.append(Alert("runtime_unsupported", beat.last_error))
    point = session.get(CollectionCheckpoint, LIVE_STREAM)
    if point is not None and point.updated_at is not None and now - point.updated_at > CHECKPOINT_STALL:
        stalled = int((now - point.updated_at).total_seconds())
        alerts.append(Alert("checkpoint_stalled", f"live checkpoint {point.last_block} unchanged for {stalled} s"))
    blocked = session.scalars(select(CollectionJob).where(CollectionJob.status == "blocked").order_by(CollectionJob.id)).all()
    for job in blocked:
        alerts.append(Alert("job_blocked", f"job {job.id} ({job.kind}): {job.last_error or 'no error recorded'}"))
    if disk_free_bytes is not None and disk_space_low(disk_free_bytes):
        alerts.append(Alert("disk_low", f"{disk_free_bytes // 1024**3} GiB free"))
    return alerts


def disk_free(path: Path) -> int | None:
    try:
        return shutil.disk_usage(path).free
    except OSError:
        return None


def check(url: str, *, now: datetime | None = None, disk_path: Path | None = None) -> list[Alert]:
    """Ping, evaluate, and store one `health` sample. A failed ping is an alert with nothing written."""
    log = logging.getLogger("btis.monitoring")
    ok, error = probe_database(url)
    if not ok:
        alerts = [Alert("database_down", error or "database_probe_failed")]
    else:
        when = now or datetime.now(timezone.utc)
        free = disk_free(disk_path or Path("/"))
        engine = create_engine(url, poolclass=NullPool)
        try:
            with Session(engine) as session:
                alerts = evaluate(session, now=when, disk_free_bytes=free)
                point = session.get(CollectionCheckpoint, LIVE_STREAM)
                session.add(
                    SystemHealth(
                        process="health",
                        sampled_at=when,
                        database_ok=True,
                        committed_height=point.last_block if point is not None else None,
                        disk_free_bytes=free,
                        last_error="; ".join(alert.name for alert in alerts)[:500] or None,
                    )
                )
                session.commit()
        finally:
            engine.dispose()
    for alert in alerts:
        log.warning(alert.detail, extra={"alert": alert.name, "status": "alert"})
    if not alerts:
        log.info("healthy", extra={"status": "ok"})
    return alerts


def main(argv: list[str] | None = None) -> int:
    """One health check. Exits 1 when any alert is raised, so the timer unit shows the failure."""
    from app.config.loader import load_config
    from app.core.logging import configure_logging
    from app.workers.cli import build_parser
    from app.workers.service import is_service, preflight

    parser = build_parser("btis-health")
    parser.add_argument("--disk-path", type=Path, default=Path("/"), help="Filesystem whose free space is checked")
    args = parser.parse_args(argv)
    settings = load_config(args.config, require_database=True)
    configure_logging(settings.log.level, "health")
    if is_service():
        from app.workers.service import check_mode, service_env_file

        service_env_file()
        check_mode(settings, settings.database_url)
    else:
        preflight(settings, service=False, urls=(settings.database_url,))
    alerts = check(settings.database_url, disk_path=args.disk_path)
    if alerts:
        from app.monitoring.notify import send_monitor_message

        send_monitor_message("BTIS health: " + ", ".join(alert.name for alert in alerts))
    return EXIT_ALERT if alerts else 0


if __name__ == "__main__":
    from app.workers.service import main_entry

    main_entry("health", main)
