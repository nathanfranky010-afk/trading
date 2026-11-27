"""Strategy command. `--run` evaluates stored lifecycles. The default command does not open the database.

Exit 0 means the pass committed, the lock was held, or SIGTERM/SIGINT rolled the open transaction back.
A database error is retried once after 2 seconds. The second failure exits 75. Configuration exits 78.
The advisory lock name is `strategies`.
"""

from __future__ import annotations

import logging
import signal
import time

from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.config.loader import load_config
from app.core.errors import ConfigError
from app.core.logging import configure_logging
from app.workers.cli import build_parser
from app.workers.schedule import run_scheduled

LOCK = "strategies"
_RETRY_DELAY_SECONDS = 2
_stop = False


def main(argv: list[str] | None = None) -> int:
    parser = build_parser("btis-strategies")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--run", action="store_true", help="Evaluate stored lifecycles and write signals once")
    mode.add_argument("--follow", action="store_true", help="Repeat the pass after btas.schedule_seconds")
    args = parser.parse_args(argv)
    settings = load_config(args.config, require_database=True)
    configure_logging(settings.log.level, "strategies")
    log = logging.getLogger("btis.workers")
    if not args.run and not args.follow:
        log.info("configuration accepted; pass --run to open the database")
        return 0
    if args.follow and settings.btas.schedule_seconds is None:
        raise ConfigError("btas.schedule_seconds is not set")
    from app.core.errors import LockHeld
    from app.database.locks import role_lock
    from app.strategy.publish import StrategyInterrupted, publish, research_registry
    from app.workers.service import is_service, preflight

    preflight(settings, service=is_service(), urls=(settings.database_url,))
    _install_stop_handlers()
    engine = create_engine(settings.database_url)
    from app.blockchain.adaptation import load_compatible

    with Session(engine) as session:
        load_compatible(session)

    def once() -> None:
        for attempt in (1, 2):
            started = time.perf_counter()
            try:
                with role_lock(engine, LOCK):
                    with Session(engine) as session:
                        try:
                            result = publish(session, research_registry(), stop=lambda: _stop)
                        except StrategyInterrupted:
                            session.rollback()
                            log.info("stopped before commit", extra={"status": "stopped", "exit_code": 0})
                            return
                        session.commit()
                elapsed = time.perf_counter() - started
                log.info(
                    "status=%s stored=%s rejected=%s decision=%s watermark=%s ingestion=%s lag_blocks=%s elapsed=%.3f",
                    result.status,
                    result.stored,
                    result.rejected,
                    result.decision_block,
                    result.watermark_block,
                    result.ingestion_block,
                    result.lag_blocks,
                    elapsed,
                    extra={
                        "status": result.status,
                        "rows": result.stored,
                        "height": result.watermark_block,
                        "lag_blocks": result.lag_blocks,
                    },
                )
                return
            except LockHeld as exc:
                log.info("%s; this pass is skipped", exc, extra={"status": "skipped", "exit_code": 0})
                return
            except OperationalError:
                if attempt == 2:
                    raise
                log.info("database unavailable; retrying once in %s s", _RETRY_DELAY_SECONDS, extra={"status": "retry"})
                time.sleep(_RETRY_DELAY_SECONDS)

    try:
        return run_scheduled(
            once,
            settings.btas.schedule_seconds if args.follow else None,
            sleep=time.sleep,
            stop=lambda: _stop,
        )
    finally:
        engine.dispose()


def _install_stop_handlers() -> None:
    def request(signum, _frame) -> None:
        del signum
        global _stop
        _stop = True

    signal.signal(signal.SIGTERM, request)
    signal.signal(signal.SIGINT, request)


if __name__ == "__main__":
    from app.workers.service import main_entry

    main_entry("strategies", main)
