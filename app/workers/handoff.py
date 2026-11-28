"""Export published scores at one cutoff. The database is opened read-only."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.analytics.handoff import export_scores
from app.config.loader import load_config
from app.core.logging import configure_logging
from app.workers.cli import build_parser

DEFAULT_DIR = Path("exports/btas")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser("btis-handoff")
    parser.add_argument("--as-of-block", type=int, required=True)
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Directory for CSV, Parquet, and manifest.json. Default: BTIS_HANDOFF_DIR or exports/btas",
    )
    args = parser.parse_args(argv)
    if args.as_of_block < 0:
        raise SystemExit("as-of-block must be >= 0")
    settings = load_config(args.config, require_database=True)
    configure_logging(settings.log.level, "handoff")
    directory = args.output or Path(os.environ.get("BTIS_HANDOFF_DIR", str(DEFAULT_DIR)))
    engine = create_engine(settings.database_url, poolclass=NullPool)
    try:
        with Session(engine) as session:
            session.connection().exec_driver_sql("SET TRANSACTION READ ONLY")
            manifest = export_scores(session, directory, args.as_of_block)
            session.rollback()
    finally:
        engine.dispose()
    logging.getLogger("btis.workers").info(
        "exported scores through block %s",
        args.as_of_block,
        extra={"rows": manifest["coverage"]["score_rows"], "directory": str(directory)},
    )
    print(json.dumps(manifest, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    from app.workers.service import main_entry

    main_entry("handoff", main)
