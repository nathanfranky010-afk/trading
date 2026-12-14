"""One Telegram message for a health or daily alert. The bot token is not logged."""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping

from app.analytics.telegram import TelegramSend, credentials, post_message, public_failure

log = logging.getLogger("btis.monitoring")


def send_monitor_message(
    text: str,
    *,
    environ: Mapping[str, str] | None = None,
    post: Callable[[str, str, str], None] | None = None,
) -> bool:
    """Send `text` when both Telegram settings are present. Returns whether it was accepted."""
    if "BTIS_TELEGRAM_BOT_TOKEN" in text:
        text = "BTIS monitor alert"
    found = credentials(environ)
    if found is None:
        return False
    token, chat_id = found
    sender = post or post_message
    try:
        sender(token, chat_id, text[:3500])
    except TelegramSend as exc:
        log.warning("monitor telegram not sent: %s", public_failure(exc, token))
        return False
    return True
