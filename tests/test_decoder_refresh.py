"""A follow pass binds a spec stored after startup. A second bind is a no-op. A bind error does not skip the pass."""

from __future__ import annotations

import logging
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.blockchain.adaptation import DECODER_ID, baseline_digests, readset_hash, refresh_stored_decoders
from app.blockchain.runtimes import EXTRA, SPEC_NAME
from app.blockchain.spec_gate import spec_status
from app.database.models import Block, RuntimeDecoder
from app.database.models.btss import StrategyRun
from app.paper.pricing import execution_market
from app.workers.paper import _follow_prepare, follow_loop

WHEN = datetime(2026, 12, 15, 4, 0, tzinfo=timezone.utc)


class _Catch(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(record.getMessage())


@contextmanager
def _captured(logger_name: str, level: int):
    logger = logging.getLogger(logger_name)
    handler = _Catch()
    handler.setLevel(level)
    previous = logger.level
    was_disabled = logger.disabled
    logger.disabled = False
    logger.addHandler(handler)
    logger.setLevel(level)
    try:
        yield handler
    finally:
        logger.removeHandler(handler)
        logger.setLevel(previous)
        logger.disabled = was_disabled


class _Decoder:
    def __init__(self, spec: int, fingerprint: str) -> None:
        self.spec_version = spec
        self.status = "COMPATIBLE"
        self.execution_enabled = False
        self.spec_name = SPEC_NAME
        self.decoder_id = DECODER_ID
        self.readset_hash = fingerprint


class _Store:
    def __init__(self) -> None:
        self.rows: list[_Decoder] = []

    def get(self, model, key):
        if model is RuntimeDecoder:
            for row in self.rows:
                if row.spec_version == key:
                    return row
        return None

    def scalars(self, _query):
        rows = self.rows

        class _Found:
            def all(self) -> list:
                return list(rows)

        return _Found()


def _session_factory(store: _Store):
    class _Factory:
        def __init__(self, engine) -> None:
            del engine

        def __enter__(self):
            return store

        def __exit__(self, *exc) -> bool:
            return False

    return _Factory


def _clear(*specs: int) -> None:
    for spec in specs:
        EXTRA.pop(spec, None)


class _Pricing:
    def get(self, model, key):
        if model is StrategyRun:
            return SimpleNamespace(status="completed", version_id=1, evaluated_at=WHEN)
        if model is Block and key == 100:
            return SimpleNamespace(
                spec_version=506,
                block_time=WHEN,
                block_number=100,
                block_hash="h",
                parent_hash="p",
            )
        return None

    def scalar(self, _query):
        return WHEN


def _signal():
    return SimpleNamespace(
        run_id="run",
        version_id=1,
        as_of_block=100,
        as_of=WHEN,
        action="BUY",
        expires_at=WHEN + timedelta(hours=1),
        lifecycle_id=1,
        netuid=1,
        signal_id="sell-or-buy",
    )


def _account():
    return SimpleNamespace(id=1, opened_at=WHEN)


def _price(monkeypatch) -> str | None:
    monkeypatch.setattr(
        "app.paper.pricing.latest_review",
        lambda _session, _version: SimpleNamespace(status="APPROVED", reviewed_at=WHEN),
    )
    _pin, reason = execution_market(
        _Pricing(),
        _account(),
        _signal(),
        observed_at=WHEN + timedelta(seconds=1),
        max_spot_age=5,
    )
    return reason


def test_the_next_paper_pass_binds_a_newly_stored_spec(monkeypatch) -> None:
    fingerprint = readset_hash(baseline_digests())
    store = _Store()
    store.rows.append(_Decoder(502, fingerprint))
    monkeypatch.setattr("sqlalchemy.orm.Session", _session_factory(store))
    monkeypatch.setattr("app.workers.paper._prepare", lambda *args: None)
    _clear(502, 506)
    try:
        assert refresh_stored_decoders(object()) == 1
        assert spec_status(502).supported is True
        assert spec_status(506).supported is False
        assert _price(monkeypatch) == "unsupported_spec"

        store.rows.append(_Decoder(506, fingerprint))
        passes = {"n": 0}

        def once() -> None:
            passes["n"] += 1

        assert follow_loop(
            once=once,
            prepare=lambda: _follow_prepare(object(), 1, None, 1),
            status=lambda: "running",
            sleep=lambda _seconds: None,
            stop=lambda: passes["n"] >= 1,
            interval=12,
        ) == 0
        assert passes["n"] == 1
        assert spec_status(506).supported is True
        assert _price(monkeypatch) != "unsupported_spec"
    finally:
        _clear(502, 506)


def test_rebinding_an_already_bound_spec_is_a_no_op(monkeypatch) -> None:
    fingerprint = readset_hash(baseline_digests())
    store = _Store()
    store.rows.append(_Decoder(506, fingerprint))
    monkeypatch.setattr("sqlalchemy.orm.Session", _session_factory(store))
    _clear(506)
    try:
        with _captured("btis.runtime", logging.INFO) as caught:
            assert refresh_stored_decoders(object()) == 1
            assert refresh_stored_decoders(object()) == 0
        assert caught.messages.count("bound stored decoder for spec 506") == 1
        assert spec_status(506).supported is True
    finally:
        _clear(506)


def test_a_bind_error_is_logged_and_the_pass_continues(monkeypatch) -> None:
    def fail(_engine) -> int:
        raise RuntimeError("down")

    monkeypatch.setattr("app.blockchain.adaptation.bind_stored_decoders", fail)
    monkeypatch.setattr("app.workers.paper._prepare", lambda *args: None)
    ran = {"n": 0}

    def once() -> None:
        ran["n"] += 1

    with _captured("btis.workers", logging.WARNING) as caught:
        assert follow_loop(
            once=once,
            prepare=lambda: _follow_prepare(object(), 1, None, 1),
            status=lambda: "running",
            sleep=lambda _seconds: None,
            stop=lambda: ran["n"] >= 1,
            interval=12,
        ) == 0
    assert ran["n"] == 1
    assert "stored decoder bind failed: RuntimeError" in caught.messages


def test_strategies_follow_continues_when_a_later_bind_fails(monkeypatch) -> None:
    from app.workers import strategies

    calls = {"n": 0}
    published = {"n": 0}

    def bind(_engine) -> int:
        calls["n"] += 1
        if calls["n"] > 1:
            raise RuntimeError("down")
        return 0

    monkeypatch.setattr("app.blockchain.adaptation.bind_stored_decoders", bind)
    monkeypatch.setattr(
        strategies,
        "load_config",
        lambda *args, **kwargs: SimpleNamespace(
            database_url="postgresql://u@localhost/btis_test",
            log=SimpleNamespace(level="INFO"),
            btas=SimpleNamespace(schedule_seconds=1),
        ),
    )
    monkeypatch.setattr(strategies, "configure_logging", lambda *args, **kwargs: None)
    monkeypatch.setattr(strategies, "create_engine", lambda *args, **kwargs: SimpleNamespace(dispose=lambda: None))
    monkeypatch.setattr("app.workers.service.preflight", lambda *args, **kwargs: None)
    monkeypatch.setattr("app.workers.service.is_service", lambda: False)

    class _Session:
        def __enter__(self):
            return self

        def __exit__(self, *exc) -> bool:
            return False

        def commit(self) -> None:
            return None

    @contextmanager
    def _lock(*args, **kwargs):
        yield

    def publish(*args, **kwargs):
        published["n"] += 1
        return SimpleNamespace(
            status="idle",
            stored=0,
            rejected=0,
            skipped_blocks=0,
            decision_block=None,
            watermark_block=None,
            ingestion_block=None,
            lag_blocks=None,
        )

    monkeypatch.setattr(strategies, "Session", lambda engine: _Session())
    monkeypatch.setattr("app.database.locks.role_lock", _lock)
    monkeypatch.setattr("app.strategy.publish.publish", publish)
    strategies._stop = False
    sleeps = {"n": 0}

    def sleep(_seconds: float) -> None:
        sleeps["n"] += 1
        if sleeps["n"] >= 2:
            strategies._stop = True

    monkeypatch.setattr(strategies.time, "sleep", sleep)
    try:
        with _captured("btis.workers", logging.WARNING) as caught:
            assert strategies.main(["--follow"]) == 0
    finally:
        strategies._stop = False
    assert published["n"] >= 1
    assert "stored decoder bind failed: RuntimeError" in caught.messages


def test_live_collect_rebinds_before_the_run(monkeypatch) -> None:
    from app.workers import live

    refreshes = {"n": 0}

    def refresh(_engine) -> int:
        refreshes["n"] += 1
        return 0

    monkeypatch.setattr("app.blockchain.adaptation.bind_stored_decoders", lambda _engine: 0)
    monkeypatch.setattr("app.blockchain.adaptation.refresh_stored_decoders", refresh)
    monkeypatch.setattr(
        live,
        "load_config",
        lambda *args, **kwargs: SimpleNamespace(
            database_url="postgresql://u@localhost/btis_test",
            log=SimpleNamespace(level="INFO"),
            chain=SimpleNamespace(),
        ),
    )
    monkeypatch.setattr(live, "configure_logging", lambda *args, **kwargs: None)
    monkeypatch.setattr("sqlalchemy.create_engine", lambda *args, **kwargs: SimpleNamespace(dispose=lambda: None))
    monkeypatch.setattr("app.workers.service.preflight", lambda *args, **kwargs: None)
    monkeypatch.setattr("app.workers.service.is_service", lambda: False)
    monkeypatch.setattr(live, "live_checkpoint", lambda _engine: None)

    @contextmanager
    def _lock(*args, **kwargs):
        yield

    async def serve(_settings):
        return 1

    monkeypatch.setattr("app.database.locks.role_lock", _lock)
    monkeypatch.setattr("app.collectors.blocks.service.serve", serve)
    assert live.main(["--collect"]) == 0
    assert refreshes["n"] == 1
