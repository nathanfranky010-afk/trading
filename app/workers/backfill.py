"""Historical backfill command.

`gap` fills the live stream from its checkpoint to the finalized head, then exits.
`range --from A --to B` backfills a historical range below the live checkpoint and resumes its job.
`range --pools-only --netuids 129-135` writes missing pool rows for stored blocks and resumes its own job.
`status` lists block and pool backfill jobs. Without a command, only the configuration is checked.
"""

from __future__ import annotations

import json
import logging

from app.config.loader import load_config
from app.core.errors import ChainUnavailable, QualityError, RuntimeUnsupported
from app.core.logging import configure_logging
from app.workers.cli import build_parser

LIVE_LOCK = "live_blocks"
RANGE_LOCK = "backfill_range"
POOL_LOCK = "backfill_pools"
ARCHIVE_BATCH = 1
# Blocks 9,521,466 through 9,584,696 are the stored history gap. The range command resumes inside it.
HISTORY_GAP = (9_521_466, 9_584_696)


def _parser():
    parser = build_parser("btis-backfill")
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("gap", help="Fill the live stream from its checkpoint to the finalized head")
    span = commands.add_parser("range", help="Backfill a historical block range below the live checkpoint")
    span.add_argument("span", nargs="?", help="START-END, as used by btis-backfill@START-END.service")
    span.add_argument("--from", dest="start", type=int)
    span.add_argument("--to", dest="end", type=int)
    span.add_argument("--batch", type=int, default=ARCHIVE_BATCH, help="Heights fetched together. One avoids a 24-way archive fan-out.")
    span.add_argument("--interval", type=float, default=1.0, help="Seconds to wait between blocks. 0 disables the wait.")
    span.add_argument("--pools-only", action="store_true", help="Write missing pool rows for blocks that are already stored.")
    span.add_argument("--netuids", help="Netuids for --pools-only. Commas and ranges, for example 129-135.")
    span.add_argument("--concurrency", type=int, default=16, help="Pool reads in flight. The cap is 32.")
    commands.add_parser("status", help="List block and pool backfill jobs")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    settings = load_config(args.config, require_database=True)
    configure_logging(settings.log.level, "backfill")
    log = logging.getLogger("btis.workers")
    if args.command is None:
        log.info("configuration accepted; pass gap, range, or status")
        return 0
    require_backfill_database(settings.database_url)
    if args.command == "range":
        args.start, args.end = range_bounds(args.span, args.start, args.end)
        args.netuid_list = _pool_args(args)
    from sqlalchemy import create_engine
    from sqlalchemy.pool import NullPool

    from app.workers.service import is_service, preflight

    preflight(settings, service=is_service(), urls=(settings.database_url,))
    engine = create_engine(settings.database_url, poolclass=NullPool)
    from app.blockchain.adaptation import bind_stored_decoders

    bind_stored_decoders(engine)
    try:
        if args.command == "status":
            print(json.dumps(job_rows(engine), indent=2, default=str))
            return 0
        if args.command == "gap":
            return _gap(settings, engine)
        if args.netuid_list is not None:
            return _pools(settings, engine, args.start, args.end, args.netuid_list, args.concurrency)
        return _range(settings, engine, args.start, args.end, args.batch, args.interval)
    finally:
        engine.dispose()


def require_backfill_database(url: str) -> str:
    """Backfill writes only to a database whose name ends in `_test`. Production `btis` is refused."""
    from sqlalchemy.engine import make_url

    from app.core.errors import ConfigError

    name = make_url(url).database or ""
    if name == "btis" or not name.endswith("_test"):
        raise ConfigError(f"backfill writes only to a database whose name ends in _test, not {name!r}")
    return url


def range_bounds(span: str | None, start: int | None, end: int | None) -> tuple[int, int]:
    from app.core.errors import ConfigError

    if span is not None:
        if start is not None or end is not None:
            raise ConfigError("give START-END or --from/--to, not both")
        parts = span.split("-")
        if len(parts) != 2 or not all(part.isdigit() for part in parts):
            raise ConfigError(f"range {span!r} must be START-END")
        return int(parts[0]), int(parts[1])
    if start is None or end is None:
        raise ConfigError("range needs START-END or both --from and --to")
    return start, end


def parse_netuids(text: str) -> tuple[int, ...]:
    """Accept `129-135`, `129,131`, and `129-131,140`. Ranges are inclusive."""
    from app.core.errors import ConfigError

    found: list[int] = []
    for part in text.split(","):
        piece = part.strip()
        if not piece:
            raise ConfigError(f"netuid list {text!r} has an empty entry")
        bounds = piece.split("-")
        if len(bounds) == 1:
            if not bounds[0].isdigit():
                raise ConfigError(f"netuid {piece!r} is not an integer")
            found.append(int(bounds[0]))
            continue
        if len(bounds) != 2 or not all(bound.isdigit() for bound in bounds):
            raise ConfigError(f"netuid range {piece!r} must be START-END")
        start, end = int(bounds[0]), int(bounds[1])
        if end < start:
            raise ConfigError(f"netuid range {piece!r} is empty")
        found.extend(range(start, end + 1))
    if not found:
        raise ConfigError("pool backfill needs at least one netuid")
    return tuple(dict.fromkeys(found))


def _pool_args(args) -> tuple[int, ...] | None:
    from app.collectors.historical.blocks import POOL_CONCURRENCY_CAP
    from app.core.errors import ConfigError

    if args.pools_only and not args.netuids:
        raise ConfigError("--pools-only needs --netuids")
    if args.netuids and not args.pools_only:
        raise ConfigError("--netuids is only used with --pools-only")
    if not args.pools_only:
        return None
    if args.concurrency < 1 or args.concurrency > POOL_CONCURRENCY_CAP:
        raise ConfigError(f"concurrency must be from 1 to {POOL_CONCURRENCY_CAP}")
    return parse_netuids(args.netuids)


def job_rows(engine) -> list[dict]:
    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from app.collectors.historical.blocks import KIND, POOL_KIND, SOURCE
    from app.database.models import CollectionJob

    with Session(engine) as session:
        rows = session.scalars(
            select(CollectionJob)
            .where(CollectionJob.source == SOURCE, CollectionJob.kind.in_((KIND, POOL_KIND)))
            .order_by(CollectionJob.id)
        ).all()
        return [
            {
                "id": row.id,
                "kind": row.kind,
                "start_block": row.start_block,
                "end_block": row.end_block,
                "cursor": row.cursor,
                "status": row.status,
                "attempt": row.attempt,
                "last_error": row.last_error,
            }
            for row in rows
        ]


def _gap(settings, engine) -> int:
    from app.blockchain.sdk import SdkChainReader
    from app.collectors.blocks.catchup import catch_up, live_pace
    from app.database.locks import role_lock
    from app.workers.live import live_checkpoint, run_until_signal, serve_with_retry

    async def attempt() -> int:
        reader = SdkChainReader(settings.chain)
        try:
            await reader.connect()
            return await catch_up(reader, engine, **live_pace(settings.collection, historical=True))
        finally:
            await reader.close()

    def work():
        return serve_with_retry(attempt, progress=lambda: live_checkpoint(engine))

    with role_lock(engine, LIVE_LOCK):
        run_until_signal(work())
    return 0


def _range(settings, engine, start: int, end: int, batch: int, interval: float = 0) -> int:
    from sqlalchemy.orm import Session

    from app.blockchain.sdk import SdkChainReader
    from app.collectors.historical.blocks import range_job, run_range
    from app.database.locks import role_lock
    from app.workers.live import run_until_signal, serve_with_retry

    with role_lock(engine, RANGE_LOCK):
        with Session(engine) as session:
            job = range_job(session, start, end)
            session.commit()
            job_id = job.id

        async def attempt():
            reader = SdkChainReader(settings.chain)
            try:
                await reader.connect()
                job = await run_range(reader, engine, job_id, batch=batch, interval=interval)
            finally:
                await reader.close()
            if job.status == "paused":
                raise ChainUnavailable(job.last_error or "chain read failed; the job resumes from its cursor")
            return job

        def cursor():
            from app.database.models import CollectionJob

            with Session(engine) as session:
                return session.get(CollectionJob, job_id).cursor

        result = run_until_signal(serve_with_retry(attempt, progress=cursor))
    if result is None:
        return 0
    log = logging.getLogger("btis.workers")
    log.info("job %s", result.status, extra={"job_id": result.id, "status": result.status, "stream": f"backfill_{result.id}"})
    if result.status == "blocked":
        error = result.last_error or ""
        if error.startswith("RuntimeUnsupported"):
            raise RuntimeUnsupported(error)
        raise QualityError(error)
    return 0


def _pools(settings, engine, start: int, end: int, netuids: tuple[int, ...], concurrency: int) -> int:
    from sqlalchemy.orm import Session

    from app.blockchain.sdk import SdkChainReader
    from app.collectors.historical.blocks import pool_range_job, run_pool_range
    from app.database.locks import role_lock
    from app.workers.live import run_until_signal, serve_with_retry

    with role_lock(engine, POOL_LOCK):
        with Session(engine) as session:
            job = pool_range_job(session, start, end, netuids)
            session.commit()
            job_id = job.id

        async def attempt():
            reader = SdkChainReader(settings.chain)
            try:
                await reader.connect()
                job = await run_pool_range(reader, engine, job_id, concurrency=concurrency)
            finally:
                await reader.close()
            if job.status == "paused":
                raise ChainUnavailable(job.last_error or "chain read failed; the job resumes from its cursor")
            return job

        def cursor():
            from app.database.models import CollectionJob

            with Session(engine) as session:
                return session.get(CollectionJob, job_id).cursor

        result = run_until_signal(serve_with_retry(attempt, progress=cursor))
    if result is None:
        return 0
    log = logging.getLogger("btis.workers")
    log.info("job %s", result.status, extra={"job_id": result.id, "status": result.status, "stream": f"pools_{result.id}"})
    if result.status == "blocked":
        raise QualityError(result.last_error or "")
    return 0


if __name__ == "__main__":
    from app.workers.service import main_entry

    main_entry("backfill", main)
