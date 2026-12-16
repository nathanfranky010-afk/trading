"""Strategy command. `--run` evaluates stored lifecycles. The default command does not open the database.

Exit 0 means the pass committed, the lock was held, or SIGTERM/SIGINT rolled the open transaction back.
A database error is retried once after 2 seconds. The second failure exits 75. Configuration exits 78.
The advisory lock name is `strategies`.
"""

from __future__ import annotations

import logging
import time

from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.config.loader import load_config
from app.core.errors import ConfigError
from app.core.logging import configure_logging
from app.workers.catchup import add_catchup_arguments, policy_from_args
from app.workers.cli import build_parser
from app.workers.schedule import install_stop, run_scheduled

LOCK = "strategies"
_RETRY_DELAY_SECONDS = 2
_stop = False


def main(argv: list[str] | None = None) -> int:
    parser = build_parser("btis-strategies")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--run", action="store_true", help="Evaluate stored lifecycles and write signals once")
    mode.add_argument("--follow", action="store_true", help="Repeat the pass after btas.schedule_seconds")
    add_catchup_arguments(parser)
    args = parser.parse_args(argv)
    settings = load_config(args.config, require_database=True)
    configure_logging(settings.log.level, "strategies")
    log = logging.getLogger("btis.workers")
    if not args.run and not args.follow:
        log.info("configuration accepted; pass --run to open the database")
        return 0
    if args.follow and settings.btas.schedule_seconds is None:
        raise ConfigError("btas.schedule_seconds is not set")
    catchup = policy_from_args("STRATEGIES", args)
    from app.core.errors import LockHeld
    from app.database.locks import role_lock
    from app.strategy.publish import HistoryCache, StrategyInterrupted, publish, research_registry
    from app.workers.service import is_service, preflight

    preflight(settings, service=is_service(), urls=(settings.database_url,))
    restore_stop = _install_stop_handlers()
    engine = create_engine(settings.database_url)
    history_cache = HistoryCache()
    from app.blockchain.adaptation import bind_stored_decoders

    bind_stored_decoders(engine)

    def once() -> None:
        if args.follow:
            from app.blockchain.adaptation import refresh_stored_decoders

            refresh_stored_decoders(engine)
        for attempt in (1, 2):
            started = time.perf_counter()
            try:
                with role_lock(engine, LOCK):
                    with Session(engine) as session:
                        try:
                            from app.realtime.policy import bind_inline

                            with bind_inline(settings):
                                result = publish(
                                    session, research_registry(), stop=lambda: _stop, catchup=catchup, history_cache=history_cache,
                                )
                                from datetime import datetime, timezone

                                from app.realtime.policy import apply_inline

                                apply_inline(session, settings, datetime.now(timezone.utc), result.watermark_block)
                        except StrategyInterrupted:
                            session.rollback()
                            log.info("stopped before commit", extra={"status": "stopped", "exit_code": 0})
                            return
                        session.commit()
                        from app.realtime.paper_wake import announce_signal

                        if result.decision_block is not None:
                            announce_signal(settings, "pass", int(result.decision_block))
                elapsed = time.perf_counter() - started
                log.info(
                    "status=%s stored=%s rejected=%s skipped=%s decision=%s watermark=%s ingestion=%s lag_blocks=%s elapsed=%.3f",
                    result.status,
                    result.stored,
                    result.rejected,
                    result.skipped_blocks,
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
        if args.follow and _block_trigger(settings):
            return _follow_blocks(settings, engine, once)
        return run_scheduled(
            once,
            settings.btas.schedule_seconds if args.follow else None,
            sleep=time.sleep,
            stop=lambda: _stop,
        )
    except KeyboardInterrupt:
        log.info("stopped")
        return 0
    finally:
        restore_stop()
        engine.dispose()


def _block_trigger(settings) -> bool:
    realtime = getattr(settings, "realtime", None)
    return bool(
        realtime is not None
        and realtime.enabled
        and getattr(realtime, "strategy_on_block", False)
        and realtime.redis_url
    )


def _follow_blocks(settings, engine, fallback) -> int:
    """Evaluate on each stored block. A quiet minute still runs the existing pass."""
    from app.realtime.decide import listen
    from app.realtime.sync import CHANNEL, _load_redis, connect
    from app.realtime.store import FeatureStore

    log = logging.getLogger("btis.workers")
    client = connect(_load_redis(), settings.realtime.redis_url)
    store = FeatureStore(client, block_window=settings.realtime.block_window, bar_window=settings.realtime.bar_window)
    pubsub = client.pubsub(ignore_subscribe_messages=True)
    pubsub.subscribe(CHANNEL)

    def on_notice(number: int) -> None:
        _record(engine, store, settings, number, bar=False, log=log)

    return listen(
        pubsub,
        stop=lambda: _stop,
        on_bar=on_notice,
        on_block=on_notice,
        fallback=fallback,
        timeout=float(settings.btas.schedule_seconds or 60),
    )


def _record(engine, store, settings, number: int, *, bar: bool, log) -> None:
    from sqlalchemy.orm import Session

    from app.core.errors import LockHeld
    from app.database.locks import role_lock
    from app.realtime.decide import record_from_store

    started = time.perf_counter()
    try:
        from app.realtime.policy import bind_inline

        with role_lock(engine, LOCK), bind_inline(settings), Session(engine) as session:
            stored = record_from_store(session, store, number, bar=bar)
            from datetime import datetime, timezone

            from app.database.models.btss import StrategyCheckpoint
            from app.realtime.policy import apply_inline
            from app.strategy.registry import CONSUMER

            checkpoint = session.get(StrategyCheckpoint, CONSUMER)
            watermark = None if checkpoint is None else checkpoint.watermark_block
            apply_inline(session, settings, datetime.now(timezone.utc), watermark)
            session.commit()
            from app.realtime.paper_wake import announce_signal

            announce_signal(settings, "block", int(number))
        log.info(
            "realtime strategy block=%s bar=%s stored=%s seconds=%.3f",
            number,
            bar,
            stored,
            time.perf_counter() - started,
        )
    except LockHeld as exc:
        log.info("%s; this pass is skipped", exc)
    except Exception as exc:
        log.warning("realtime strategy skipped: %s", type(exc).__name__)


def _install_stop_handlers():
    def mark() -> None:
        global _stop
        _stop = True

    return install_stop(mark)


if __name__ == "__main__":
    from app.workers.service import main_entry

    main_entry("strategies", main)
