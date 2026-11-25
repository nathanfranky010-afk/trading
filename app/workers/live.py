"""Live collector command. `--collect` runs the finalized loop."""

from __future__ import annotations

import asyncio
import logging
import signal
import time

from app.config.loader import load_config
from app.core.logging import configure_logging
from app.workers.cli import build_parser

LOCK = "live_blocks"


def main(argv: list[str] | None = None) -> int:
    parser = build_parser("btis-live")
    parser.add_argument(
        "--collect",
        action="store_true",
        help="Subscribe to finalized blocks and write them",
    )
    args = parser.parse_args(argv)
    settings = load_config(args.config, require_database=True)
    configure_logging(settings.log.level, "live")
    if not args.collect:
        logging.getLogger("btis.workers").info(
            "configuration accepted; pass --collect to open the chain"
        )
        return 0
    from sqlalchemy import create_engine
    from sqlalchemy.pool import NullPool

    from app.collectors.blocks.service import serve
    from app.database.locks import role_lock
    from app.workers.service import is_service, preflight

    preflight(settings, service=is_service(), urls=(settings.database_url,))
    engine = create_engine(settings.database_url, poolclass=NullPool)
    from sqlalchemy.orm import Session

    from app.blockchain.adaptation import load_compatible

    with Session(engine) as session:
        load_compatible(session)
    try:
        with role_lock(engine, LOCK):
            run_until_signal(serve_with_retry(lambda: serve(settings), progress=lambda: live_checkpoint(engine)))
            return 0
    finally:
        engine.dispose()


def live_checkpoint(engine) -> int | None:
    from sqlalchemy.orm import Session

    from app.collectors.blocks.store import checkpoint

    with Session(engine) as session:
        return checkpoint(session)[0]


RETRY_FIRST_SECONDS = 15
RETRY_CAP_SECONDS = 600
_LIMIT_MARKERS = (
    "budget_exhausted",
    "load_shed",
    "historical_references",
    "historical_work",
    "eligible_backends_exhausted",
)


def _provider_limited(exc: BaseException) -> bool:
    text = str(exc)
    return any(marker in text for marker in _LIMIT_MARKERS)


async def serve_with_retry(
    start,
    *,
    sleep=asyncio.sleep,
    clock=time.monotonic,
    progress=None,
    first: float = RETRY_FIRST_SECONDS,
    cap: float = RETRY_CAP_SECONDS,
):
    """Reconnect after ChainUnavailable with doubling delays. Every other error ends the run.

    The delay starts again from `first` after a run that lasted `cap` seconds, or that changed
    `progress()` (for example the stored checkpoint).
    """
    from app.core.errors import ChainUnavailable

    log = logging.getLogger("btis.workers")
    delay = first
    while True:
        started = clock()
        marker = progress() if progress is not None else None
        try:
            return await start()
        except ChainUnavailable as exc:
            advanced = progress is not None and progress() != marker
            # A provider budget error is not cured by a new socket. Keep waiting
            # even when the cursor moved or the attempt ran long.
            if not _provider_limited(exc) and (advanced or clock() - started >= cap):
                delay = first
            log.warning(
                "chain unavailable; reconnecting in %.0f s: %s",
                delay,
                str(exc)[:300],
                extra={"error_class": type(exc.__cause__ or exc).__name__, "status": "retry"},
            )
            await sleep(delay)
            delay = min(cap, delay * 2)


def run_until_signal(coroutine):
    """Run until the coroutine ends or SIGTERM/SIGINT cancels it. Returns its result, or None after a signal."""
    log = logging.getLogger("btis.workers")

    async def runner():
        task = asyncio.ensure_future(coroutine)
        loop = asyncio.get_running_loop()
        stopping: list[str] = []

        def stop(name: str) -> None:
            stopping.append(name)
            task.cancel()

        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, stop, sig.name)
        try:
            return await task
        except asyncio.CancelledError:
            if not stopping:
                raise
            log.info("stopped by %s", stopping[0], extra={"exit_code": 0})
            return None
        finally:
            for sig in (signal.SIGTERM, signal.SIGINT):
                loop.remove_signal_handler(sig)

    return asyncio.run(runner())


if __name__ == "__main__":
    from app.workers.service import main_entry

    main_entry("live", main)
