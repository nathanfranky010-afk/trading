"""Send one Telegram test message, or deliver open alerts when delivery is enabled.

``--test`` does not open the database and does not read the chain. The bot token
is read from the environment and is not printed.
"""

from __future__ import annotations

import logging
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from app.analytics.telegram import TEST_TEXT, TelegramSend, credentials, post_message, public_failure, safe_deliver
from app.config.loader import load_config
from app.core.logging import configure_logging
from app.workers.cli import build_parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser("btis-telegram")
    parser.add_argument("--test", action="store_true", help="Send one test message and exit")
    args = parser.parse_args(argv)
    if args.test:
        return send_test(args.config)
    settings = load_config(args.config, require_database=True)
    configure_logging(settings.log.level, "telegram")
    log = logging.getLogger("btis.telegram")
    if not settings.btas.alerts.telegram.enabled:
        log.info("telegram delivery is disabled")
        return 0
    engine = create_engine(settings.database_url, poolclass=NullPool)
    try:
        safe_deliver(engine, settings)
    finally:
        engine.dispose()
    return 0


def send_test(config: Path | None) -> int:
    settings = load_config(config, require_database=False)
    configure_logging(settings.log.level, "telegram")
    found = credentials()
    if found is None:
        print("BTIS_TELEGRAM_BOT_TOKEN and BTIS_TELEGRAM_CHAT_ID are required")
        return 1
    token, chat_id = found
    try:
        post_message(token, chat_id, TEST_TEXT)
    except TelegramSend as exc:
        print(public_failure(exc, token))
        return 1
    print("telegram test sent")
    return 0


if __name__ == "__main__":
    from app.workers.service import main_entry

    main_entry("telegram", main)
