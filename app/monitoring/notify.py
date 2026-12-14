"""One Telegram message for a health or daily alert. The bot token is not logged."""

from __future__ import annotations

import json
import logging
import os
from collections.abc import Callable, Mapping
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.analytics.telegram import TelegramSend, credentials, post_message, public_failure

log = logging.getLogger("btis.monitoring")
REPEAT = timedelta(hours=1)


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


def _state_path(path: Path | None) -> Path:
    if path is not None:
        return path
    raw = os.environ.get("BTIS_MONITOR_STATE", "").strip()
    if raw:
        return Path(raw)
    return Path.home() / ".local/state/btis/monitor-notify.json"


def _load_state(path: Path) -> dict:
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def _sent_at(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)


def announce(
    kind: str,
    names: list[str],
    *,
    prefix: str,
    now: datetime | None = None,
    state_path: Path | None = None,
    environ: Mapping[str, str] | None = None,
    post: Callable[[str, str, str], None] | None = None,
    repeat: timedelta = REPEAT,
) -> bool:
    """Send once when a failure starts, at most once per `repeat` while it lasts, and once when it clears."""
    moment = now or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        raise ValueError("observation time must be timezone-aware")
    path = _state_path(state_path)
    state = _load_state(path)
    slot = state.get(kind) if isinstance(state.get(kind), dict) else {}
    previous = slot.get("names") if isinstance(slot.get("names"), list) else []
    sent_at = _sent_at(slot.get("sent_at"))
    current = sorted({name for name in names if name})
    if not current:
        if not previous:
            return False
        sent = send_monitor_message(f"{prefix}: recovered", environ=environ, post=post)
        if sent:
            state[kind] = {"names": [], "sent_at": moment.isoformat()}
            _store_state(path, state)
        return sent
    entering = not previous
    due = sent_at is None or moment - sent_at >= repeat
    if not entering and not due:
        state[kind] = {"names": current, "sent_at": slot.get("sent_at")}
        _store_state(path, state)
        return False
    sent = send_monitor_message(f"{prefix}: " + ", ".join(current), environ=environ, post=post)
    state[kind] = {"names": current, "sent_at": moment.isoformat() if sent else slot.get("sent_at")}
    _store_state(path, state)
    return sent


def _store_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
