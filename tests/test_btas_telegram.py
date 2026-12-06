"""Telegram delivery is off by default, deduped, and unable to stop analytics."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from app.analytics.telegram import (
    BATCH_LIMIT,
    MAX_ATTEMPTS,
    TEST_TEXT,
    TelegramSend,
    alert_text,
    deliver_telegram,
    due_alerts,
    post_message,
    public_failure,
    safe_deliver,
)
from app.config.loader import load_config
from app.database.models import AlertDelivery, AnalysisAlert
from app.workers import telegram as worker
from app.workers.service import repository_head

WHEN = datetime(2026, 11, 28, 1, 0, tzinfo=timezone.utc)
TOKEN = "123456:telegram-bot-secret"


class _Rows:
    def __init__(self, rows: list[object]) -> None:
        self._rows = rows

    def all(self) -> list[object]:
        return list(self._rows)


class Store:
    def __init__(self, *alerts: AnalysisAlert) -> None:
        self.alerts = list(alerts)
        self.deliveries: list[AlertDelivery] = []
        self.commits = 0

    def scalars(self, statement: object) -> _Rows:
        entity = statement.column_descriptions[0]["entity"]
        if entity is AnalysisAlert:
            return _Rows(self.alerts)
        if entity is AlertDelivery:
            return _Rows(self.deliveries)
        return _Rows([])

    def add(self, row: AlertDelivery) -> None:
        if row not in self.deliveries:
            self.deliveries.append(row)

    def commit(self) -> None:
        self.commits += 1


def _alert(key: str, opened: datetime, *, closed: datetime | None = None, block: int = 10) -> AnalysisAlert:
    return AnalysisAlert(
        alert_key=key,
        opened_at=opened,
        as_of_block=block,
        evidence={"type": "score", "netuid": 15, "value": "25"},
        closed_at=closed,
    )


def _settings(*, enabled: bool = True, cooldown: int = 3600) -> SimpleNamespace:
    return SimpleNamespace(
        database_url="postgresql+psycopg://u@localhost/btis_test",
        log=SimpleNamespace(level="INFO"),
        btas=SimpleNamespace(
            alert_cooldown_seconds=cooldown,
            alerts=SimpleNamespace(telegram=SimpleNamespace(enabled=enabled)),
        ),
    )


def test_delivery_is_off_unless_configured(tmp_path) -> None:
    settings = load_config(require_database=False, environ={}, env_file=tmp_path / "missing.env")
    assert settings.btas.alerts.telegram.enabled is False
    assert settings.btas.alert_cooldown_seconds == 3600
    posts: list[str] = []
    assert deliver_telegram(Store(_alert("gap", WHEN)), settings, now=WHEN, post=lambda *args: posts.append("x"), environ={}) == 0
    assert posts == []


def test_a_sent_alert_is_not_sent_again_and_a_later_key_waits_for_cooldown() -> None:
    early = _alert("gap", WHEN)
    later = _alert("gap", WHEN + timedelta(hours=2))
    other = _alert("other", WHEN)
    closed = _alert("closed", WHEN, closed=WHEN)
    store = Store(early, later, other, closed)
    posts: list[str] = []

    def post(token: str, chat_id: str, text: str) -> None:
        posts.append(text)

    assert deliver_telegram(store, _settings(), now=WHEN, post=post, environ=_env()) == 2
    assert len(posts) == 2
    assert TOKEN not in "\n".join(posts)
    saved = [row.status for row in store.deliveries]
    assert saved == ["sent", "sent"]
    again = deliver_telegram(store, _settings(), now=WHEN + timedelta(minutes=5), post=post, environ=_env())
    assert again == 0
    assert len(posts) == 2
    after = deliver_telegram(store, _settings(), now=WHEN + timedelta(seconds=3600), post=post, environ=_env())
    assert after == 1
    assert len(posts) == 3
    assert posts[0] == "type: score\nsubnet: 15\nvalue: 25\nblock: 10\ntime: 2026-11-28T01:00:00Z"
    bare = AnalysisAlert(alert_key="gap", opened_at=WHEN, as_of_block=10, evidence=None, closed_at=None)
    assert alert_text(bare) == "type: gap\nsubnet: \nvalue: \nblock: 10\ntime: 2026-11-28T01:00:00Z"


def test_temporary_failures_back_off_and_then_stop() -> None:
    store = Store(_alert("gap", WHEN))
    calls = {"n": 0}

    def post(token: str, chat_id: str, text: str) -> None:
        calls["n"] += 1
        raise TelegramSend(503, temporary=True)

    assert deliver_telegram(store, _settings(), now=WHEN, post=post, environ=_env()) == 0
    assert calls["n"] == 1
    assert store.deliveries[0].attempt_count == 1
    assert store.deliveries[0].next_attempt_at == WHEN + timedelta(seconds=1)
    assert deliver_telegram(store, _settings(), now=WHEN, post=post, environ=_env()) == 0
    assert calls["n"] == 1
    assert deliver_telegram(store, _settings(), now=WHEN + timedelta(seconds=1), post=post, environ=_env()) == 0
    assert calls["n"] == 2
    deliver_telegram(store, _settings(), now=WHEN + timedelta(seconds=10), post=post, environ=_env())
    assert calls["n"] == 3
    assert store.deliveries[0].attempt_count == MAX_ATTEMPTS
    deliver_telegram(store, _settings(), now=WHEN + timedelta(days=1), post=post, environ=_env())
    assert calls["n"] == 3


def test_a_rejected_chat_is_not_retried() -> None:
    store = Store(_alert("gap", WHEN))
    calls = {"n": 0}

    def post(token: str, chat_id: str, text: str) -> None:
        calls["n"] += 1
        raise TelegramSend(401, temporary=False)

    deliver_telegram(store, _settings(), now=WHEN, post=post, environ=_env())
    deliver_telegram(store, _settings(), now=WHEN + timedelta(days=1), post=post, environ=_env())
    assert calls["n"] == 1
    assert store.deliveries[0].attempt_count == MAX_ATTEMPTS


def test_the_bot_token_is_absent_from_the_failure_log() -> None:
    store = Store(_alert("gap", WHEN))
    records: list[str] = []

    class _Handler(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(record.getMessage())

    logger = logging.getLogger("btis.telegram")
    handler = _Handler()
    logger.addHandler(handler)
    try:

        def post(token: str, chat_id: str, text: str) -> None:
            raise RuntimeError(f"https://api.telegram.org/bot{token}/sendMessage")

        deliver_telegram(store, _settings(), now=WHEN, post=post, environ=_env())
    finally:
        logger.removeHandler(handler)
    assert records
    assert TOKEN not in "\n".join(records)
    assert public_failure(RuntimeError(TOKEN), TOKEN) == "RuntimeError"


def test_one_pass_sends_at_most_one_batch() -> None:
    alerts = [_alert(f"k{index}", WHEN + timedelta(seconds=index)) for index in range(BATCH_LIMIT + 2)]
    store = Store(*alerts)
    posts: list[str] = []
    deliver_telegram(store, _settings(cooldown=0), now=WHEN + timedelta(days=1), post=lambda *args: posts.append("x"), environ=_env())
    assert len(posts) == BATCH_LIMIT


def test_send_message_posts_to_the_bot_api(monkeypatch) -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = request.read()
        return httpx.Response(200, json={"ok": True})

    def fake_post(url: str, **kwargs: object) -> httpx.Response:
        return httpx.Client(transport=httpx.MockTransport(handler)).post(url, **kwargs)

    monkeypatch.setattr(httpx, "post", fake_post)
    post_message(TOKEN, "42", TEST_TEXT)
    assert seen["url"] == f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    body = seen["body"]
    assert isinstance(body, bytes)
    assert b"Not a trading instruction." in body
    assert TOKEN.encode() not in body


def test_http_401_is_permanent_and_hides_the_token(monkeypatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"ok": False, "description": f"bot{TOKEN}"})

    monkeypatch.setattr(
        httpx,
        "post",
        lambda url, **kwargs: httpx.Client(transport=httpx.MockTransport(handler)).post(url, **kwargs),
    )
    with pytest.raises(TelegramSend) as caught:
        post_message(TOKEN, "42", "hello")
    assert caught.value.temporary is False
    assert caught.value.status == 401
    assert TOKEN not in str(caught.value)


def test_a_delivery_error_does_not_escape(monkeypatch) -> None:
    class _Boom:
        def __enter__(self) -> _Boom:
            raise RuntimeError("database refused")

        def __exit__(self, *exc: object) -> bool:
            return False

    monkeypatch.setattr("app.analytics.telegram.Session", lambda engine: _Boom())
    safe_deliver(object(), _settings(enabled=True))


def test_analytics_continues_when_delivery_raises(monkeypatch, caplog) -> None:
    from contextlib import contextmanager

    from app.workers import analytics

    @contextmanager
    def _lock(engine: object, name: str):
        yield object()

    class _Session:
        def __enter__(self) -> _Session:
            return self

        def __exit__(self, *exc: object) -> bool:
            return False

        def commit(self) -> None:
            return None

        def flush(self) -> None:
            return None

        def expunge_all(self) -> None:
            return None

    monkeypatch.setattr(analytics, "load_config", lambda *args, **kwargs: _settings(enabled=True))
    monkeypatch.setattr(analytics, "configure_logging", lambda *args, **kwargs: None)
    monkeypatch.setattr(analytics, "create_engine", lambda *args, **kwargs: SimpleNamespace(dispose=lambda: None))
    monkeypatch.setattr(analytics, "Session", lambda engine: _Session())
    monkeypatch.setattr("app.workers.service.preflight", lambda *args, **kwargs: None)
    monkeypatch.setattr("app.workers.service.is_service", lambda: False)
    monkeypatch.setattr("app.analytics.publish.publish", lambda session: None)
    monkeypatch.setattr("app.analytics.pipeline.run_pipeline", lambda *args, **kwargs: [])
    monkeypatch.setattr("app.blockchain.adaptation.bind_stored_decoders", lambda engine: 0)
    monkeypatch.setattr("app.database.locks.role_lock", _lock)
    monkeypatch.setattr(analytics, "safe_deliver", lambda engine, settings: (_ for _ in ()).throw(RuntimeError(TOKEN)))
    with caplog.at_level(logging.WARNING, logger="btis.workers"):
        assert analytics.main(["--run"]) == 0
    assert TOKEN not in caplog.text
    assert "telegram delivery stopped: RuntimeError" in caplog.text


def test_the_test_command_sends_one_message_without_printing_the_token(monkeypatch, capsys) -> None:
    seen: dict[str, str] = {}

    def post(token: str, chat_id: str, text: str) -> None:
        seen["token"] = token
        seen["chat"] = chat_id
        seen["text"] = text

    monkeypatch.setattr(worker, "credentials", lambda: (TOKEN, "42"))
    monkeypatch.setattr(worker, "post_message", post)
    assert worker.main(["--test"]) == 0
    assert seen["text"] == TEST_TEXT
    captured = capsys.readouterr()
    assert "telegram test sent" in captured.out
    assert TOKEN not in captured.out
    assert TOKEN not in captured.err


def test_the_test_command_refuses_a_blank_token(monkeypatch, capsys) -> None:
    monkeypatch.setattr(worker, "credentials", lambda: None)
    assert worker.main(["--test"]) == 1
    captured = capsys.readouterr()
    assert "BTIS_TELEGRAM_BOT_TOKEN" in captured.out
    assert TOKEN not in captured.out


def test_migration_follows_0344_and_only_adds_a_table() -> None:
    text = Path("migrations/versions/0345_telegram_delivery.py").read_text(encoding="utf-8")
    upgrade, downgrade = text.split("def downgrade")
    assert 'revision = "0345_telegram_delivery"' in text
    assert 'down_revision = "0344_indicator_version"' in text
    assert "CREATE TABLE IF NOT EXISTS btis.alert_deliveries" in upgrade
    assert "DROP TABLE" not in upgrade
    assert "ALTER TABLE btis.analysis_alerts" not in text
    assert "DROP TABLE IF EXISTS btis.alert_deliveries" in downgrade
    parent = Path("migrations/versions/0344_indicator_version.py").read_text(encoding="utf-8")
    assert 'revision = "0344_indicator_version"' in parent
    assert repository_head() == "0349_pool_lifecycle_index"


def test_live_collection_does_not_call_telegram() -> None:
    text = Path("app/workers/live.py").read_text(encoding="utf-8")
    assert "telegram" not in text
    assert "sendMessage" not in text


def test_due_alerts_skip_a_key_inside_the_cooldown() -> None:
    sent = AlertDelivery(
        alert_key="gap",
        opened_at=WHEN,
        destination="telegram",
        status="sent",
        attempt_count=1,
        last_attempt_at=WHEN,
        sent_at=WHEN,
        next_attempt_at=None,
    )
    later = _alert("gap", WHEN + timedelta(minutes=10))
    assert due_alerts([later], [sent], WHEN + timedelta(minutes=10), timedelta(seconds=3600)) == []
    assert due_alerts([later], [sent], WHEN + timedelta(seconds=3600), timedelta(seconds=3600)) == [later]


def _env() -> dict[str, str]:
    return {"BTIS_TELEGRAM_BOT_TOKEN": TOKEN, "BTIS_TELEGRAM_CHAT_ID": "42"}
