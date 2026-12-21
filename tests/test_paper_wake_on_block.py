"""Wake paper on a stored finalized block and prefer newly eligible BUY retries."""

from __future__ import annotations

import os
import time
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.config.loader import environment_value, load_config, project_root
from app.core.errors import ConfigError
from app.database.models import Block
from app.database.models.btps import PaperAccount, PaperAttempt, PaperOrder
from app.database.models.btss import SignalHistory, StrategyCheckpoint
from app.database.partitions import ensure_block_span
from app.paper.account import open_account
from app.paper.boundary import authorize
from app.paper.policy import PaperRiskLimits, stored_policy
from app.paper.pricing import execution_market
from app.paper.recheck import RECHECK_LIMIT, recheck_unvalidated, unvalidated_retries
from app.paper.worker import arm, returns_provider
from app.realtime.paper_wake import follow_wait, signal_wait
from app.realtime.sync import CHANNEL, intake_sync
from app.strategy.registry import CONSUMER
from app.strategy.validation import approve_strategy, validate_signal
from app.workers.paper import follow_loop
from tests.test_paper_recheck import LAG, SIZE, TAO, WHEN, _block, _lifecycles, _market, _signal, _signal_block, _strategy

MISSING = Path("/tmp/btis-no-such-env-file")


def _load(**environ):
    return load_config(
        project_root() / "config" / "base.yaml",
        require_database=False,
        environ=environ,
        env_file=MISSING,
    )


def test_wake_on_block_defaults_off_and_reads_the_environment() -> None:
    settings = _load()
    assert settings.paper.wake_on_block is False
    enabled = _load(BTIS_PAPER_WAKE_ON_BLOCK="true")
    assert enabled.paper.wake_on_block is True
    disabled = _load(BTIS_PAPER_WAKE_ON_BLOCK="false")
    assert disabled.paper.wake_on_block is False
    with pytest.raises(ConfigError, match="BTIS_PAPER_WAKE_ON_BLOCK"):
        _load(BTIS_PAPER_WAKE_ON_BLOCK="maybe")


def test_flag_off_keeps_the_existing_signal_wait(monkeypatch) -> None:
    seen = {}

    def fake_signal_wait(settings):
        seen["called"] = True
        seen["flag"] = settings.paper.wake_on_block
        return None

    monkeypatch.setattr("app.realtime.paper_wake.signal_wait", fake_signal_wait)
    settings = _load(
        BTIS_REALTIME_ENABLED="true",
        BTIS_REALTIME_PAPER_ON_SIGNAL="true",
        BTIS_REDIS_URL="redis://127.0.0.1:6379/0",
    )
    assert settings.paper.wake_on_block is False
    assert follow_wait(settings) is None
    assert seen == {"called": True, "flag": False}
    quiet = _load()
    assert signal_wait(quiet) is None


class _PubSub:
    def __init__(self, messages=None, error=None) -> None:
        self.channels = []
        self.messages = list(messages or [])
        self.error = error
        self.timeouts = []

    def subscribe(self, *channels) -> None:
        self.channels.extend(channels)

    def get_message(self, timeout=None):
        self.timeouts.append(timeout)
        if self.error is not None:
            raise self.error
        if self.messages:
            return self.messages.pop(0)
        return None


class _Client:
    def __init__(self, pubsub: _PubSub) -> None:
        self._pubsub = pubsub

    def pubsub(self, ignore_subscribe_messages=True):
        return self._pubsub


def test_a_stored_block_notice_returns_before_the_interval(monkeypatch) -> None:
    pubsub = _PubSub(messages=[{"type": "message", "channel": CHANNEL, "data": '{"block": 40}'}])
    monkeypatch.setattr("app.realtime.sync._load_redis", lambda: object())
    monkeypatch.setattr("app.realtime.sync.connect", lambda _redis, _url: _Client(pubsub))
    settings = _load(
        BTIS_PAPER_WAKE_ON_BLOCK="true",
        BTIS_REALTIME_ENABLED="true",
        BTIS_REALTIME_INTAKE="true",
        BTIS_REDIS_URL="redis://127.0.0.1:6379/0",
    )
    wait = follow_wait(settings)
    assert wait is not None
    started = time.perf_counter()
    wait(12)
    assert time.perf_counter() - started < 1
    assert pubsub.channels == [CHANNEL]
    assert pubsub.timeouts == [12.0]


def test_both_flags_listen_for_blocks_and_signals(monkeypatch) -> None:
    pubsub = _PubSub()
    monkeypatch.setattr("app.realtime.sync._load_redis", lambda: object())
    monkeypatch.setattr("app.realtime.sync.connect", lambda _redis, _url: _Client(pubsub))
    settings = _load(
        BTIS_PAPER_WAKE_ON_BLOCK="true",
        BTIS_REALTIME_ENABLED="true",
        BTIS_REALTIME_PAPER_ON_SIGNAL="true",
        BTIS_REDIS_URL="redis://127.0.0.1:6379/0",
    )
    wait = follow_wait(settings)
    assert wait is not None
    wait(12)
    assert pubsub.channels == [CHANNEL, "btis:rt:signal"]


def test_redis_down_at_startup_falls_back_to_the_interval(monkeypatch) -> None:
    def refuse(*_args, **_kwargs):
        raise ConnectionError("redis down")

    monkeypatch.setattr("app.realtime.sync._load_redis", lambda: object())
    monkeypatch.setattr("app.realtime.sync.connect", refuse)
    settings = _load(
        BTIS_PAPER_WAKE_ON_BLOCK="true",
        BTIS_REALTIME_ENABLED="true",
        BTIS_REDIS_URL="redis://127.0.0.1:6379/0",
    )
    assert follow_wait(settings) is None
    seen = []
    flags = {"stop": False}

    def sleep(step: float) -> None:
        seen.append(step)
        flags["stop"] = True

    follow_loop(
        once=lambda: seen.append("once"),
        status=lambda: "running",
        sleep=sleep,
        stop=lambda: flags["stop"],
        wait=follow_wait(settings),
        interval=12,
    )
    assert seen[0] == "once"
    assert sum(step for step in seen if isinstance(step, float)) > 0


def test_redis_error_mid_run_falls_back_to_the_interval(monkeypatch) -> None:
    pubsub = _PubSub(error=ConnectionError("redis dropped"))
    monkeypatch.setattr("app.realtime.sync._load_redis", lambda: object())
    monkeypatch.setattr("app.realtime.sync.connect", lambda _redis, _url: _Client(pubsub))
    settings = _load(
        BTIS_PAPER_WAKE_ON_BLOCK="true",
        BTIS_REALTIME_ENABLED="true",
        BTIS_REDIS_URL="redis://127.0.0.1:6379/0",
    )
    wait = follow_wait(settings)
    assert wait is not None
    seen = []
    flags = {"stop": False}

    def sleep(step: float) -> None:
        seen.append(step)
        flags["stop"] = True

    follow_loop(
        once=lambda: seen.append("once"),
        status=lambda: "running",
        sleep=sleep,
        stop=lambda: flags["stop"],
        wait=wait,
        interval=12,
    )
    assert seen[0] == "once"
    assert sum(step for step in seen if isinstance(step, float)) > 0


def test_a_block_notice_runs_the_pass_without_the_sleep() -> None:
    seen = []
    flags = {"stop": False}

    def wait(interval: float) -> None:
        seen.append(interval)
        flags["stop"] = True

    def sleep(_step: float) -> None:
        raise AssertionError("the interval sleep ran")

    follow_loop(
        once=lambda: seen.append("once"),
        status=lambda: "running",
        sleep=sleep,
        stop=lambda: flags["stop"],
        wait=wait,
        interval=12,
    )
    assert seen == ["once", 12]


def test_intake_announces_a_stored_block_when_strategy_notices_are_off(monkeypatch) -> None:
    published = []

    class Store:
        def __init__(self, *_args, **_kwargs) -> None:
            pass

        def apply(self, _row):
            return "inserted"

    class Client:
        def publish(self, channel, message) -> None:
            published.append((channel, message))

    monkeypatch.setattr("app.realtime.sync._load_redis", lambda: object())
    monkeypatch.setattr("app.realtime.sync.connect", lambda _redis, _url: Client())
    monkeypatch.setattr("app.realtime.store.FeatureStore", Store)
    monkeypatch.setattr(
        "app.realtime.sync.load_blocks",
        lambda *_args, **_kwargs: [SimpleNamespace(block_number=40, block_hash="h", arrived_at=None, subnets={})],
    )
    monkeypatch.setattr("app.realtime.sync.enrich_unclassified", lambda *_args, **_kwargs: None)
    monkeypatch.setattr("app.realtime.sync._trace_intake", lambda *_args, **_kwargs: None)
    settings = _load(
        BTIS_REALTIME_ENABLED="true",
        BTIS_REALTIME_INTAKE="true",
        BTIS_REDIS_URL="redis://127.0.0.1:6379/0",
    )
    assert settings.realtime.strategy_on_block is False
    intake_sync(object(), settings, [40])
    assert published and published[0][0] == CHANNEL
    assert "40" in published[0][1]


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


@pytest.mark.usefixtures("paper_fixture_clock")
def test_newly_eligible_buys_are_taken_ahead_of_older_retries() -> None:
    url = _url()
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            session = Session(bind=connection)
            signal_block = _signal_block(session)
            watermark = signal_block + 40
            ensure_block_span(connection, signal_block - 2, watermark + 1)
            for number in range(signal_block - 2, watermark + 1):
                _block(session, number)
            session.flush()
            first, second = _lifecycles(session, signal_block)
            _market(session, first, second, signal_block)
            version, run = _strategy(session, signal_block)
            approve_strategy(session, version.id, "research-operator", "wake fixture", WHEN)
            account = open_account(session, "wake-recheck-paper", 100 * TAO, WHEN)
            authorize(session, "REALTIME_PAPER", account.account_id, "wake-recheck-run")
            worker = arm(session, account.account_id, SIZE, Decimal("0.01"), Decimal("0.05"), WHEN)
            worker.last_block = watermark
            worker.last_signal_id = "wake-head"
            checkpoint = session.get(StrategyCheckpoint, CONSUMER)
            if checkpoint is None:
                session.add(StrategyCheckpoint(consumer=CONSUMER, watermark_block=watermark, updated_at=WHEN))
            else:
                checkpoint.watermark_block = watermark
                checkpoint.updated_at = WHEN
            older = []
            for index in range(RECHECK_LIMIT + 1):
                block = signal_block + index
                signal = _signal(session, version, run, first, f"wake-old-{index:02d}", block)
                validate_signal(session, signal.signal_id, "research-operator", WHEN + timedelta(hours=1), WHEN)
                session.add(
                    PaperAttempt(
                        account_id=account.account_id,
                        signal_id=signal.signal_id,
                        block_number=block,
                        reason="awaiting_execution_block",
                    )
                )
                older.append(signal)
            fresh = _signal(session, version, run, first, "wake-fresh", signal_block + 20)
            validate_signal(session, fresh.signal_id, "research-operator", WHEN + timedelta(hours=1), WHEN)
            session.add(
                PaperAttempt(
                    account_id=account.account_id,
                    signal_id=fresh.signal_id,
                    block_number=fresh.as_of_block,
                    reason="unvalidated",
                )
            )
            session.flush()
            baseline = unvalidated_retries(session, account.account_id, watermark, LAG, RECHECK_LIMIT)
            assert [row.signal_id for row in baseline] == [row.signal_id for row in older[:RECHECK_LIMIT]]
            assert fresh.signal_id not in {row.signal_id for row in baseline}
            chosen = unvalidated_retries(
                session,
                account.account_id,
                watermark,
                LAG,
                RECHECK_LIMIT,
                prioritize_fresh_buys=True,
            )
            assert chosen[0].signal_id == fresh.signal_id
            assert len(chosen) == RECHECK_LIMIT
            assert [row.signal_id for row in chosen[1:]] == [row.signal_id for row in older[: RECHECK_LIMIT - 1]]
            again = unvalidated_retries(
                session,
                account.account_id,
                watermark,
                LAG,
                RECHECK_LIMIT,
                prioritize_fresh_buys=True,
            )
            assert [row.signal_id for row in again] == [row.signal_id for row in chosen]
            transaction.rollback()
    finally:
        engine.dispose()


def test_a_prioritized_buy_still_waits_for_a_block_at_or_after_activation(monkeypatch) -> None:
    url = _url()
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            session = Session(bind=connection)
            signal_block = _signal_block(session)
            watermark = signal_block + 5
            ensure_block_span(connection, signal_block - 2, watermark + 1)
            for number in range(signal_block - 2, signal_block + 1):
                _block(session, number)
            session.flush()
            first, second = _lifecycles(session, signal_block)
            _market(session, first, second, signal_block)
            version, run = _strategy(session, signal_block)
            approve_strategy(session, version.id, "research-operator", "wake clock", WHEN)
            fresh = _signal(session, version, run, first, "wake-clock", signal_block)
            activated = WHEN + timedelta(seconds=30)
            validate_signal(session, fresh.signal_id, "research-operator", WHEN + timedelta(hours=1), activated)
            account = open_account(session, "wake-clock-paper", 100 * TAO, WHEN)
            authorize(session, "REALTIME_PAPER", account.account_id, "wake-clock-run")
            worker = arm(session, account.account_id, SIZE, Decimal("0.01"), Decimal("0.05"), WHEN)
            checkpoint = session.get(StrategyCheckpoint, CONSUMER)
            if checkpoint is None:
                session.add(StrategyCheckpoint(consumer=CONSUMER, watermark_block=watermark, updated_at=WHEN))
            else:
                checkpoint.watermark_block = watermark
                checkpoint.updated_at = WHEN
            session.add(
                PaperAttempt(
                    account_id=account.account_id,
                    signal_id=fresh.signal_id,
                    block_number=signal_block,
                    reason="unvalidated",
                )
            )
            session.flush()
            chosen = unvalidated_retries(
                session,
                account.account_id,
                watermark,
                LAG,
                RECHECK_LIMIT,
                prioritize_fresh_buys=True,
            )
            assert [row.signal_id for row in chosen] == [fresh.signal_id]
            observed = activated + timedelta(seconds=5)
            monkeypatch.setattr("app.paper.pricing.utc_now", lambda: observed)
            monkeypatch.setattr("app.paper.recheck._now", lambda: observed)
            paper_account = session.get(PaperAccount, account.account_id)
            pin, reason = execution_market(
                session,
                paper_account,
                fresh,
                observed_at=observed,
                max_spot_age=10,
            )
            assert pin is None
            assert reason == "awaiting_execution_block"
            history = session.scalar(
                select(SignalHistory.effective_at).where(
                    SignalHistory.signal_id == fresh.signal_id,
                    SignalHistory.state == "ACTIVE",
                )
            )
            assert history == activated
            stored = session.scalar(select(func.max(Block.block_time)))
            assert stored < activated
            policy = stored_policy(worker, PaperRiskLimits())
            updated = recheck_unvalidated(
                session,
                account.account_id,
                policy,
                SIZE,
                watermark=watermark,
                max_lag_blocks=LAG,
                returns_for=returns_provider,
                prioritize_fresh_buys=True,
            )
            attempt = session.scalar(select(PaperAttempt).where(PaperAttempt.signal_id == fresh.signal_id))
            assert updated == 0
            assert attempt.reason in {"unvalidated", "awaiting_execution_block"}
            orders = session.scalars(select(PaperOrder).where(PaperOrder.account_id == account.account_id)).all()
            assert orders == []
            assert account.execution_enabled is False
            transaction.rollback()
    finally:
        engine.dispose()
