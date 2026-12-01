"""Create upcoming partitions with the migrate role.

The default command checks configuration and does not open the database.
With no extra flag it creates the anchor month and block range plus the
following months. btis_writer is not used and is not granted CREATE.

This file is the maintenance command. It is not installed as a cron job.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool

from app.config.loader import environment_value, load_config
from app.core.errors import ConfigError
from app.core.logging import configure_logging
from app.database.partitions import FORWARD_STEPS, ensure_upcoming_partitions
from app.workers.cli import build_parser
from app.workers.service import check_mode

MAINTAIN_MONTHS = 6


def main(argv: list[str] | None = None) -> int:
    parser = build_parser("btis-partitions")
    parser.add_argument(
        "--months",
        type=int,
        default=MAINTAIN_MONTHS,
        help=f"Months to keep ready, including the current one. At least {FORWARD_STEPS}.",
    )
    args = parser.parse_args(argv)
    settings = load_config(args.config, require_database=False)
    configure_logging(settings.log.level, "partitions")
    log = logging.getLogger("btis.workers")
    if args.months < FORWARD_STEPS:
        log.error("months must be at least %s", FORWARD_STEPS)
        return 78
    try:
        url = migrate_database_url()
        check_mode(settings, url, service=False)
    except ConfigError as exc:
        log.error("%s", exc)
        return 78
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.begin() as connection:
            block = connection.exec_driver_sql("SELECT COALESCE(MAX(block_number), 0) FROM btis.blocks").scalar()
            ensure_upcoming_partitions(
                connection,
                anchor_block=int(block or 0),
                anchor_time=datetime.now(timezone.utc),
                steps=args.months,
            )
    finally:
        engine.dispose()
    log.info("partition maintenance finished on %s", make_url(url).database)
    return 0


def migrate_database_url() -> str:
    """The migrate role. The writer URL is not a fallback."""
    from app.config.loader import _database_url

    value = environment_value("BTIS_MIGRATE_DATABASE_URL") or ""
    if not value:
        raise ConfigError(
            "BTIS_MIGRATE_DATABASE_URL is required for partition maintenance. "
            "Point it at btis_migrate. Do not use btis_writer and do not grant DDL to btis_writer."
        )
    return _database_url(value, "BTIS_MIGRATE_DATABASE_URL")


if __name__ == "__main__":
    from app.workers.service import main_entry

    main_entry("partitions", main)
