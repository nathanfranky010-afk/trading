"""Send open BTAS alerts through the Telegram Bot API.

Disabled unless ``btas.alerts.telegram.enabled`` is true. The bot token and chat
id are read from the environment and are never written to a log line. A failed
send is recorded and retried on a later pass. It does not raise into analytics
or ingestion.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Callable, Mapping

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config.loader import environment_value
from app.config.settings import Settings
from app.database.models import AlertDelivery, AnalysisAlert

DESTINATION = "telegram"
MAX_ATTEMPTS = 3
BACKOFF_BASE_SECONDS = 1.0
BACKOFF_CAP_SECONDS = 8.0
TIMEOUT_SECONDS = 5.0
BATCH_LIMIT = 5
API_ROOT = "https://api.telegram.org"
TEST_TEXT = "BTIS Telegram test. Research notification only. Not a trading instruction."

log = logging.getLogger("btis.telegram")


class TelegramSend(Exception):
    """A Bot API call failed. The message does not include the token or the URL."""

    def __init__(self, status: int | None, *, temporary: bool) -> None:
        self.status = status
        self.temporary = temporary
        super().__init__("telegram request failed" if status is None else f"telegram status {status}")


def credentials(environ: Mapping[str, str] | None = None) -> tuple[str, str] | None:
    """Return ``(token, chat_id)`` or None when either value is blank."""
    if environ is None:
        token = environment_value("BTIS_TELEGRAM_BOT_TOKEN") or ""
        chat_id = environment_value("BTIS_TELEGRAM_CHAT_ID") or ""
    else:
        token = environ.get("BTIS_TELEGRAM_BOT_TOKEN", "").strip()
        chat_id = environ.get("BTIS_TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        return None
    return token, chat_id


def public_failure(exc: BaseException, token: str) -> str:
    """A log fragment that cannot contain the bot token."""
    status = getattr(exc, "status", None)
    text = type(exc).__name__ if status is None else f"{type(exc).__name__} status={status}"
    if token and token in text:
        text = text.replace(token, "***")
    return text


def post_message(token: str, chat_id: str, text: str, *, timeout: float = TIMEOUT_SECONDS) -> None:
    """``sendMessage``. Transport errors and HTTP 429/5xx can be retried. Other HTTP errors cannot."""
    try:
        response = httpx.post(
            f"{API_ROOT}/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": text},
            timeout=timeout,
        )
    except httpx.HTTPError:
        raise TelegramSend(None, temporary=True) from None
    if response.status_code == 429 or response.status_code >= 500:
        raise TelegramSend(response.status_code, temporary=True) from None
    if response.status_code >= 400:
        raise TelegramSend(response.status_code, temporary=False) from None


def cooldown_for(settings: Settings) -> timedelta:
    seconds = settings.btas.alert_cooldown_seconds
    if seconds is None:
        seconds = 3600
    return timedelta(seconds=seconds)


def alert_text(alert: AnalysisAlert) -> str:
    """Plain text: alert type, subnet, value, block, and UTC time. A missing field stays blank."""
    evidence = alert.evidence if isinstance(alert.evidence, dict) else None
    opened = alert.opened_at
    if opened.tzinfo is None:
        opened = opened.replace(tzinfo=timezone.utc)
    else:
        opened = opened.astimezone(timezone.utc)
    lines = [
        f"type: {_evidence(evidence, 'type', 'alert_type') or alert.alert_key}",
        f"subnet: {_evidence(evidence, 'netuid', 'subnet')}",
        f"value: {_evidence(evidence, 'value')}",
        f"block: {alert.as_of_block}",
        f"time: {opened.strftime('%Y-%m-%dT%H:%M:%SZ')}",
    ]
    return "\n".join(lines)


def _evidence(evidence: dict | None, *keys: str) -> str:
    if not evidence:
        return ""
    for key in keys:
        value = evidence.get(key)
        if value is not None and value != "":
            return str(value)
    return ""


def due_alerts(
    alerts: list[AnalysisAlert],
    deliveries: list[AlertDelivery],
    now: datetime,
    cooldown: timedelta,
) -> list[AnalysisAlert]:
    """Open alerts that still need a send. A sent key inside the cooldown is skipped."""
    last_sent: dict[str, datetime] = {}
    by_alert: dict[tuple[str, datetime], AlertDelivery] = {}
    for row in deliveries:
        if row.destination != DESTINATION:
            continue
        by_alert[(row.alert_key, row.opened_at)] = row
        if row.status == "sent" and row.sent_at is not None:
            previous = last_sent.get(row.alert_key)
            if previous is None or row.sent_at > previous:
                last_sent[row.alert_key] = row.sent_at
    chosen: list[AnalysisAlert] = []
    for alert in sorted(alerts, key=lambda row: (row.opened_at, row.alert_key)):
        if alert.closed_at is not None:
            continue
        sent_at = last_sent.get(alert.alert_key)
        if sent_at is not None and now - sent_at < cooldown:
            continue
        existing = by_alert.get((alert.alert_key, alert.opened_at))
        if existing is not None and existing.status == "sent":
            continue
        if existing is not None and existing.attempt_count >= MAX_ATTEMPTS:
            continue
        if existing is not None and existing.next_attempt_at is not None and existing.next_attempt_at > now:
            continue
        chosen.append(alert)
    return chosen


def deliver_telegram(
    session: Session,
    settings: Settings,
    *,
    now: datetime | None = None,
    post: Callable[[str, str, str], None] | None = None,
    environ: Mapping[str, str] | None = None,
) -> int:
    """Send due alerts. Returns how many Telegram accepted. Does not raise for a failed send."""
    if not settings.btas.alerts.telegram.enabled:
        return 0
    found = credentials(environ)
    if found is None:
        log.warning("telegram is enabled and BTIS_TELEGRAM_BOT_TOKEN or BTIS_TELEGRAM_CHAT_ID is unset")
        return 0
    token, chat_id = found
    moment = now or datetime.now(timezone.utc)
    sender = post or post_message
    alerts = list(
        session.scalars(
            select(AnalysisAlert).where(AnalysisAlert.closed_at.is_(None)).order_by(AnalysisAlert.opened_at)
        ).all()
    )
    deliveries = list(session.scalars(select(AlertDelivery).where(AlertDelivery.destination == DESTINATION)).all())
    sent = 0
    for alert in due_alerts(alerts, deliveries, moment, cooldown_for(settings))[:BATCH_LIMIT]:
        if _recently_sent(deliveries, alert.alert_key, moment, cooldown_for(settings)):
            continue
        if _send_one(session, deliveries, alert, token, chat_id, moment, sender):
            sent += 1
    return sent


def safe_deliver(engine: object, settings: Settings) -> None:
    """One delivery pass. Any error is logged and swallowed."""
    if not settings.btas.alerts.telegram.enabled:
        return
    try:
        with Session(engine) as session:
            deliver_telegram(session, settings)
    except Exception as exc:
        log.warning("telegram delivery stopped: %s", public_failure(exc, ""))


def _send_one(
    session: Session,
    deliveries: list[AlertDelivery],
    alert: AnalysisAlert,
    token: str,
    chat_id: str,
    now: datetime,
    post: Callable[[str, str, str], None],
) -> bool:
    row = _row_for(session, deliveries, alert)
    row.attempt_count += 1
    row.last_attempt_at = now
    row.status = "pending"
    session.commit()
    try:
        post(token, chat_id, alert_text(alert))
    except TelegramSend as exc:
        temporary = exc.temporary
        failure = public_failure(exc, token)
    except Exception as exc:
        temporary = True
        failure = public_failure(exc, token)
    else:
        row.status = "sent"
        row.sent_at = now
        row.next_attempt_at = None
        session.commit()
        return True
    row.status = "failed"
    if not temporary:
        row.attempt_count = MAX_ATTEMPTS
        row.next_attempt_at = None
    else:
        delay = min(BACKOFF_CAP_SECONDS, BACKOFF_BASE_SECONDS * (2 ** (row.attempt_count - 1)))
        row.next_attempt_at = now + timedelta(seconds=delay)
        if row.attempt_count >= MAX_ATTEMPTS:
            row.next_attempt_at = None
    session.commit()
    log.warning("telegram send failed: %s", failure)
    return False


def _row_for(session: Session, deliveries: list[AlertDelivery], alert: AnalysisAlert) -> AlertDelivery:
    for row in deliveries:
        if row.alert_key == alert.alert_key and row.opened_at == alert.opened_at and row.destination == DESTINATION:
            return row
    row = AlertDelivery(
        alert_key=alert.alert_key,
        opened_at=alert.opened_at,
        destination=DESTINATION,
        status="pending",
        attempt_count=0,
        last_attempt_at=None,
        sent_at=None,
        next_attempt_at=None,
    )
    session.add(row)
    deliveries.append(row)
    return row


def _recently_sent(deliveries: list[AlertDelivery], alert_key: str, now: datetime, cooldown: timedelta) -> bool:
    for row in deliveries:
        if row.alert_key == alert_key and row.status == "sent" and row.sent_at is not None and now - row.sent_at < cooldown:
            return True
    return False
