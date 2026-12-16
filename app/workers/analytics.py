"""Analytics command. `--run` publishes one pass. `--follow` repeats it. The default command does not open the database."""

from __future__ import annotations

import json
import logging
import sys
import time
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.analytics.telegram import safe_deliver
from app.config.loader import load_config
from app.core.errors import ConfigError
from app.database.partitions import PartitionPrivilegeError
from app.core.logging import configure_logging
from app.workers.catchup import add_catchup_arguments, policy_from_args
from app.workers.cli import build_parser
from app.workers.schedule import install_stop, run_scheduled

_stop = False


def main(argv: list[str] | None = None) -> int:
    parser = build_parser("btis-analytics")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--run", action="store_true", help="Publish stored pools and their checkpoints once")
    mode.add_argument("--follow", action="store_true", help="Repeat the pass after btas.schedule_seconds")
    mode.add_argument("--quant-study", type=Path, metavar="ARCHIVE.json",
                      help="Run the versioned offline study on sealed observations; print JSON without opening a database")
    mode.add_argument("--quant-capture", type=int, metavar="STRIDE_BLOCKS",
                      help="Print one clock-verified research frame from the current _test warehouse head (read-only)")
    add_catchup_arguments(parser)
    args = parser.parse_args(argv)
    if args.quant_study is not None:
        from pydantic import ValidationError

        from app.analytics.quant_archive import Archive
        from app.analytics.quant_study import run_study

        try:
            archive = Archive.model_validate_json(args.quant_study.read_bytes())
            print(json.dumps(run_study(archive), allow_nan=False, sort_keys=True))
        except ValidationError as exc:
            errors = exc.errors(include_input=False, include_context=False, include_url=False)
            print(f"invalid research archive: {errors}", file=sys.stderr)
            return 2
        except (OSError, ValueError) as exc:
            print(f"research study: {exc}", file=sys.stderr)
            return 2
        return 0
    if args.quant_capture is not None:
        from pydantic import ValidationError
        from sqlalchemy.exc import SQLAlchemyError

        from app.analytics.quant_capture import export_tip
        from app.config.loader import research_database_url

        try:
            if args.quant_capture < 1:
                raise ValueError("scan stride must be positive")
            network = load_config(args.config, require_database=False).chain.network
            print(export_tip(research_database_url(), network, args.quant_capture).model_dump_json())
        except ValidationError as exc:
            errors = exc.errors(include_input=False, include_context=False, include_url=False)
            print(f"invalid capture evidence: {errors}", file=sys.stderr)
            return 2
        except (ConfigError, ValueError, RuntimeError) as exc:
            print(f"research capture refused: {exc}", file=sys.stderr)
            return 2
        except SQLAlchemyError:
            print("research capture could not read the test warehouse", file=sys.stderr)
            return 2
        return 0
    settings = load_config(args.config, require_database=True)
    configure_logging(settings.log.level, "analytics")
    log = logging.getLogger("btis.workers")
    if not args.run and not args.follow:
        log.info("configuration accepted; pass --run to open the database")
        return 0
    if args.follow and settings.btas.schedule_seconds is None:
        raise ConfigError("btas.schedule_seconds is not set")
    catchup = policy_from_args("ANALYTICS", args)
    from app.analytics.pipeline import run_pipeline
    from app.analytics.publish import publish
    from app.core.errors import LockHeld
    from app.database.locks import role_lock
    from app.workers.service import is_service, preflight

    preflight(settings, service=is_service(), urls=(settings.database_url,))
    restore_stop = _install_stop_handlers()
    engine = create_engine(settings.database_url)
    from app.blockchain.adaptation import bind_stored_decoders

    bind_stored_decoders(engine)

    def once() -> None:
        if args.follow:
            bind_stored_decoders(engine)
        try:
            with role_lock(engine, LOCK):
                with Session(engine) as session:
                    publish(session)
                    session.expunge_all()
                    for result in run_pipeline(session, settings, catchup=catchup):
                        log.info(
                            "%s %s last_block=%s rows=%s seconds=%.3f %s",
                            result.stream,
                            result.status,
                            result.last_block,
                            result.rows,
                            result.seconds,
                            result.detail or "",
                            extra={
                                "stream": result.stream,
                                "status": result.status,
                                "height": result.last_block,
                                "rows": result.rows,
                                "seconds": result.seconds,
                            },
                        )
                    session.flush()
                    session.expunge_all()
                    session.commit()
                    try:
                        from app.realtime.sync import shadow_sync

                        shadow_sync(session, settings)
                    except Exception as exc:
                        log.warning("realtime store skipped: %s", type(exc).__name__)
                    try:
                        safe_deliver(engine, settings)
                    except Exception as exc:
                        log.warning("telegram delivery stopped: %s", type(exc).__name__)
        except LockHeld as exc:
            log.info("%s; this pass is skipped", exc)

    try:
        return run_scheduled(
            once,
            settings.btas.schedule_seconds if args.follow else None,
            sleep=time.sleep,
            stop=lambda: _stop,
        )
    except PartitionPrivilegeError as exc:
        log.error("%s", exc)
        return 78
    except KeyboardInterrupt:
        log.info("stopped")
        return 0
    finally:
        restore_stop()
        engine.dispose()


def _install_stop_handlers():
    def mark() -> None:
        global _stop
        _stop = True

    return install_stop(mark)


LOCK = "analytics"


if __name__ == "__main__":
    from app.workers.service import main_entry

    main_entry("analytics", main)
