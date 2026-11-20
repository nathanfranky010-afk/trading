"""Analytics command. `--run` publishes stored pools and runs the ordered pass. The default command does not open the database."""

from __future__ import annotations

import logging

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.config.loader import load_config
from app.core.logging import configure_logging
from app.workers.cli import build_parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser("btis-analytics")
    parser.add_argument("--run", action="store_true", help="Publish stored pools and their checkpoints")
    args = parser.parse_args(argv)
    settings = load_config(args.config, require_database=True)
    configure_logging(settings.log.level, "analytics")
    if not args.run:
        logging.getLogger("btis.workers").info(
            "configuration accepted; pass --run to open the database"
        )
        return 0
    from app.analytics.pipeline import run_pipeline
    from app.analytics.publish import publish

    log = logging.getLogger("btis.workers")
    engine = create_engine(settings.database_url)
    try:
        with Session(engine) as session:
            publish(session)
            for result in run_pipeline(session, settings):
                log.info("%s %s last_block=%s rows=%s %s", result.stream, result.status, result.last_block, result.rows, result.detail or "")
            session.commit()
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
