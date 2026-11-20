"""Strategy command. `--run` evaluates stored lifecycles. The default command does not open the database."""

from __future__ import annotations

import logging

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.config.loader import load_config
from app.core.logging import configure_logging
from app.workers.cli import build_parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser("btis-strategies")
    parser.add_argument("--run", action="store_true", help="Evaluate stored lifecycles and write signals")
    args = parser.parse_args(argv)
    settings = load_config(args.config, require_database=True)
    configure_logging(settings.log.level, "strategies")
    if not args.run:
        logging.getLogger("btis.workers").info(
            "configuration accepted; pass --run to open the database"
        )
        return 0
    from app.strategy.publish import publish, research_registry

    engine = create_engine(settings.database_url)
    try:
        with Session(engine) as session:
            publish(session, research_registry())
            session.commit()
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
