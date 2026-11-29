"""Paper-trading command. It does not open the chain, and it refuses a database whose name does not end with `_test`.

The default command does not open the database. `--run` processes one checkpointed pass.
"""

from __future__ import annotations

import logging

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.config.loader import load_config, research_database_url
from app.core.errors import ConfigError
from app.core.logging import configure_logging
from app.database.models.btps import PaperAccount
from app.paper.worker import emergency_stop, pause, require_test_database, resume, run_once
from app.workers.cli import build_parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser("btis-paper")
    parser.add_argument("--run", action="store_true", help="Process the next stored signals for one paper account")
    parser.add_argument("--pause", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--stop", action="store_true")
    parser.add_argument("--account", default=None)
    parser.add_argument("--limit", type=int, default=100)
    args = parser.parse_args(argv)
    settings = load_config(args.config, require_database=False)
    configure_logging(settings.log.level, "paper")
    log = logging.getLogger("btis.workers")
    if not (args.run or args.pause or args.resume or args.stop):
        log.info("configuration accepted; pass --run to open the test database")
        return 0
    if not args.account:
        log.error("an account name is required")
        return 78
    try:
        url = require_test_database(research_database_url())
    except ConfigError as exc:
        log.error("%s", exc)
        return 78
    engine = create_engine(url)
    from app.blockchain.adaptation import bind_stored_decoders

    bind_stored_decoders(engine)
    try:
        with Session(engine) as session:
            account = session.scalar(select(PaperAccount).where(PaperAccount.name == args.account))
            if account is None:
                log.error("paper account was not found")
                return 1
            moment = account.opened_at
            if args.stop:
                emergency_stop(session, account.id, moment)
            elif args.pause:
                pause(session, account.id, moment)
            elif args.resume:
                resume(session, account.id, moment)
            else:
                result = run_once(session, account.id, limit=args.limit)
                log.info("status=%s processed=%s reason=%s", result.status, result.processed, result.reason)
            session.commit()
    finally:
        engine.dispose()
    return 0
