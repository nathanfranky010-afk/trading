"""Live collector command. `--collect` runs the finalized loop."""

from __future__ import annotations

import asyncio
import logging

from app.config.loader import load_config
from app.core.logging import configure_logging
from app.workers.cli import build_parser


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
    from app.collectors.blocks.service import serve

    asyncio.run(serve(settings))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
