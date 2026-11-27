"""Service startup checks, exit codes, locks, catch-up, backfill resume, shutdown and health alerts.

No test opens a chain socket. Database tests roll back on btis_test and touch only the
runtime boundary heights, so a running collector is not blocked.
"""

from __future__ import annotations

import asyncio
import os
import shutil
import signal
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from test_runtime_transitions import EXECUTED_BY, SPEC_NAME, Replay, _clear_heights, _database_url, _engine, _upgrades

from app.collectors.blocks import catchup
from app.collectors.blocks.service import Heartbeat
from app.collectors.historical.blocks import range_job, run_range
from app.config.loader import load_config, project_root
from app.core.errors import (
    ChainUnavailable,
    ConfigError,
    DatabaseUnavailable,
    LockHeld,
    QualityError,
    RuntimeUnsupported,
)
from app.database.locks import lock_key, role_lock
from app.database.models import Block, CollectionCheckpoint, CollectionJob, SystemHealth
from app.monitoring.health import evaluate
from app.workers import service as svc
from app.workers.backfill import range_bounds

ROOT = project_root()
UNITS = ROOT / "deployment" / "systemd"
BASE = ROOT / "config" / "base.yaml"
FIRST, LAST = 9_542_320, 9_542_322


def _settings(**env: str):
    environ = {"BTIS_DATABASE_URL": "postgresql+psycopg://u@127.0.0.1/btis_test", **env}
    return load_config(BASE, require_database=True, environ=environ, env_file=Path(os.devnull))


# Exit codes and startup checks


def test_each_failure_class_has_its_exit_code() -> None:
    assert svc.exit_code(ConfigError("x")) == 78
    assert svc.exit_code(RuntimeUnsupported("x")) == 79
    assert svc.exit_code(QualityError("x")) == 65
    for temporary in (ChainUnavailable("x"), DatabaseUnavailable("x"), LockHeld("x"), TimeoutError(), OSError()):
        assert svc.exit_code(temporary) == 75
    assert svc.exit_code(ValueError("x")) == 1


def test_run_service_turns_errors_into_exit_codes() -> None:
    def failing(exc):
        def main(argv):
            raise exc

        return main

    assert svc.run_service("test", lambda argv: 0) == 0
    assert svc.run_service("test", failing(ConfigError("bad"))) == 78
    assert svc.run_service("test", failing(RuntimeUnsupported("spec 494"))) == 79
    assert svc.run_service("test", failing(KeyboardInterrupt())) == 0


def test_units_never_restart_on_configuration_data_or_runtime_errors() -> None:
    for path in UNITS.glob("*.service"):
        text = path.read_text()
        assert "User=btis" in text, path.name
        assert "BTIS_ENV_FILE=/etc/btis/btis.env" in text, path.name
        assert "EnvironmentFile=" not in text, path.name
        assert "--reload" not in text, path.name
        if "Restart=on-failure" in text:
            assert "RestartPreventExitStatus=65 78 79" in text, path.name
            assert "StartLimitBurst=" in text, path.name
    timer = (UNITS / "btis-analytics.timer").read_text()
    assert "OnUnitInactiveSec=5min" in timer
    analytics = (UNITS / "btis-analytics.service").read_text()
    assert "app.workers.analytics --run" in analytics and "app.workers.strategies --run" in analytics
    assert "--host 127.0.0.1 --port 8766" in (UNITS / "btis-research.service").read_text()


@pytest.mark.skipif(shutil.which("systemd-analyze") is None, reason="systemd-analyze is not installed")
def test_units_pass_systemd_analyze_verify(tmp_path: Path) -> None:
    command = ""
    for line in (UNITS / "btis-api.service").read_text().splitlines():
        if line.startswith("ExecStart="):
            command = line.split("=", 1)[1].strip().split()[0]
            break
    if not command or not Path(command).is_file():
        pytest.skip(f"unit ExecStart interpreter is not on this machine: {command}")
    for path in UNITS.iterdir():
        shutil.copy(path, tmp_path / path.name)
    shutil.copy(UNITS / "btis-backfill@.service", tmp_path / "btis-backfill@9000000-9000100.service")
    names = sorted(str(p) for p in tmp_path.iterdir() if p.name != "btis-backfill@.service")
    result = subprocess.run(["systemd-analyze", "verify", "--man=no", *names], capture_output=True, text=True, check=False)
    ours = [line for line in result.stderr.splitlines() if "btis" in line]
    assert result.returncode == 0, result.stderr
    assert ours == []


def test_env_templates_hold_placeholders_only() -> None:
    for path in (ROOT / "deployment" / "env").glob("*.example"):
        for line in path.read_text().splitlines():
            if "://" in line:
                assert ":CHANGE_ME@" in line, (path.name, line.split("=")[0])
    production = (ROOT / "deployment" / "env" / "btis-production.env.example").read_text()
    assert "BTIS_PRODUCTION_APPROVED=no" in production


def test_test_mode_accepts_only_test_databases() -> None:
    settings = _settings(BTIS_MODE="test")
    assert svc.check_mode(settings, "postgresql+psycopg://u@h/btis_test") == "test"
    with pytest.raises(ConfigError, match="'btis'"):
        svc.check_mode(settings, "postgresql+psycopg://u@h/btis_test", "postgresql+psycopg://u@h/btis")


def test_production_mode_needs_approval_and_refuses_test_databases() -> None:
    unapproved = _settings(BTIS_MODE="production")
    with pytest.raises(ConfigError, match="BTIS_PRODUCTION_APPROVED"):
        svc.check_mode(unapproved, "postgresql+psycopg://u@h/btis")
    approved = _settings(BTIS_MODE="production", BTIS_PRODUCTION_APPROVED="yes")
    assert svc.check_mode(approved, "postgresql+psycopg://u@h/btis") == "production"
    with pytest.raises(ConfigError, match="btis_test"):
        svc.check_mode(approved, "postgresql+psycopg://u@h/btis_test")


def test_a_service_must_name_its_mode_and_a_manual_run_is_held_to_test() -> None:
    settings = _settings()
    with pytest.raises(ConfigError, match="BTIS_MODE"):
        svc.check_mode(settings, "postgresql+psycopg://u@h/btis_test", service=True)
    assert svc.check_mode(settings, "postgresql+psycopg://u@h/btis_test", service=False) == "test"
    with pytest.raises(ConfigError, match="'btis'"):
        svc.check_mode(settings, "postgresql+psycopg://u@h/btis", service=False)
    with pytest.raises(ConfigError, match="BTIS_MODE"):
        _settings(BTIS_MODE="staging")


def test_a_service_reads_only_a_private_named_environment_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="BTIS_ENV_FILE"):
        svc.service_env_file({})
    with pytest.raises(ConfigError, match="project .env"):
        svc.service_env_file({"BTIS_ENV_FILE": str(ROOT / ".env")})
    with pytest.raises(ConfigError, match="not found"):
        svc.service_env_file({"BTIS_ENV_FILE": str(tmp_path / "missing.env")})
    named = tmp_path / "btis.env"
    named.write_text("BTIS_MODE=test\n")
    named.chmod(0o644)
    with pytest.raises(ConfigError, match="chmod 600"):
        svc.service_env_file({"BTIS_ENV_FILE": str(named)})
    named.chmod(0o600)
    assert svc.service_env_file({"BTIS_ENV_FILE": str(named)}) == named.resolve()


def test_an_unreachable_database_is_temporary() -> None:
    with pytest.raises(DatabaseUnavailable, match="unreachable"):
        svc.check_database("postgresql+psycopg://btis_reader@127.0.0.1:1/btis_test")


def test_range_bounds_accept_a_unit_instance_name() -> None:
    assert range_bounds("9000000-9000100", None, None) == (9_000_000, 9_000_100)
    assert range_bounds(None, 5, 9) == (5, 9)
    for span, start, end in (("9000000", None, None), ("a-b", None, None), (None, 5, None), ("1-2", 1, None)):
        with pytest.raises(ConfigError):
            range_bounds(span, start, end)


def test_the_heartbeat_writes_at_most_once_per_interval(monkeypatch) -> None:
    now = [0.0]
    written: list[int] = []
    beat = Heartbeat(interval=30, clock=lambda: now[0])
    monkeypatch.setattr(Heartbeat, "write", lambda self, engine, height, **kw: (written.append(height), setattr(self, "_last", now[0])))
    for second, height in ((0, 1), (10, 2), (29, 3), (30, 4), (61, 5)):
        now[0] = second
        beat.maybe_write(None, height)
    assert written == [1, 4, 5]


# Catch-up across a gap, and resume after an interruption


@dataclass
class _Bundle:
    number: int
    spec_version: int = 493


class _Store:
    """Stands in for the database: a checkpoint and the blocks committed after it."""

    def __init__(self, last: int, fail_at: int | None = None) -> None:
        self.last = last
        self.fail_at = fail_at
        self.committed: list[int] = []
        self.spans: list[tuple[int, int]] = []


def _patch_catch_up(monkeypatch, store: _Store, head: int) -> None:
    class FakeSession:
        def __init__(self, engine):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def connection(self):
            return None

        def commit(self):
            pass

    def ingest(session, bundle, source):
        if bundle.number == store.fail_at:
            store.fail_at = None
            raise asyncio.CancelledError()
        assert bundle.number == store.last + 1
        store.committed.append(bundle.number)
        store.last = bundle.number

    async def bundle(reader, height, market):
        return _Bundle(height)

    monkeypatch.setattr(catchup, "Session", FakeSession)
    monkeypatch.setattr(catchup, "checkpoint", lambda session: (store.last, "0x"))
    monkeypatch.setattr(catchup, "ingest", ingest)
    monkeypatch.setattr(catchup, "reader_bundle", bundle)
    monkeypatch.setattr(catchup, "ensure_block_span", lambda conn, a, b: store.spans.append((a, b)))


class _Head:
    def __init__(self, head: int) -> None:
        self.head = head

    async def finalized_height(self) -> int:
        return self.head


def test_catch_up_fills_a_gap_larger_than_the_live_window(monkeypatch) -> None:
    store = _Store(last=100)
    _patch_catch_up(monkeypatch, store, head=160)
    beats: list[int] = []
    stored = asyncio.run(catchup.catch_up(_Head(160), None, market=object(), batch=24, progress=beats.append))
    assert stored == 60
    assert store.committed == list(range(101, 161))
    assert store.spans == [(101, 125), (125, 149), (149, 161)]
    assert beats == [160] * 60


def test_catch_up_resumes_from_the_last_committed_block_after_a_stop(monkeypatch) -> None:
    store = _Store(last=100, fail_at=130)
    _patch_catch_up(monkeypatch, store, head=160)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(catchup.catch_up(_Head(160), None, market=object()))
    assert store.last == 129
    asyncio.run(catchup.catch_up(_Head(160), None, market=object()))
    assert store.committed == list(range(101, 161))


def test_catch_up_stops_near_the_head_and_without_a_checkpoint(monkeypatch) -> None:
    store = _Store(last=157)
    _patch_catch_up(monkeypatch, store, head=160)
    assert asyncio.run(catchup.catch_up(_Head(160), None, market=object())) == 0
    store.last = None
    assert asyncio.run(catchup.catch_up(_Head(160), None, market=object())) == 0


# Reconnecting after the chain refuses or drops a request


def test_chain_errors_are_retried_with_doubling_delays_and_others_end_the_run() -> None:
    from app.workers.live import serve_with_retry

    outcomes = [ChainUnavailable("rate limit")] * 5 + [7]
    slept: list[float] = []

    async def start():
        outcome = outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    async def sleep(seconds):
        slept.append(seconds)

    assert asyncio.run(serve_with_retry(start, sleep=sleep, clock=lambda: 0.0, first=15, cap=100)) == 7
    assert slept == [15, 30, 60, 100, 100]

    async def broken():
        raise RuntimeUnsupported("spec 494")

    with pytest.raises(RuntimeUnsupported):
        asyncio.run(serve_with_retry(broken, sleep=sleep))


def test_a_long_run_resets_the_retry_delay() -> None:
    from app.workers.live import serve_with_retry

    now = [0.0]
    runs = [5, 5, 500, 5, 0]
    slept: list[float] = []

    async def start():
        length = runs.pop(0)
        now[0] += length
        if runs:
            raise ChainUnavailable("closed")
        return "done"

    async def sleep(seconds):
        slept.append(seconds)

    assert asyncio.run(serve_with_retry(start, sleep=sleep, clock=lambda: now[0], first=10, cap=300)) == "done"
    assert slept == [10, 20, 10, 20]


def test_a_run_that_advances_the_checkpoint_resets_the_retry_delay() -> None:
    from app.workers.live import serve_with_retry

    height = [100]
    advances = [0, 0, 7, 0, 0]
    slept: list[float] = []

    async def start():
        height[0] += advances.pop(0)
        if advances:
            raise ChainUnavailable("rate limit")
        return "done"

    async def sleep(seconds):
        slept.append(seconds)

    result = asyncio.run(serve_with_retry(start, sleep=sleep, clock=lambda: 0.0, progress=lambda: height[0], first=15, cap=600))
    assert result == "done"
    assert slept == [15, 30, 15, 30]


def test_an_archive_budget_error_keeps_waiting_after_the_cursor_advances() -> None:
    from app.workers.live import serve_with_retry

    height = [9_544_553]
    steps = [0, 1, 1, 0]
    slept: list[float] = []

    async def start():
        height[0] += steps.pop(0)
        if steps:
            raise ChainUnavailable(
                "RPC endpoint refused the request under its traffic policy: "
                "Historical work rate limit exceeded: {'budget': 'historical_references', "
                "'policy': 'historical_work', 'reason': 'budget_exhausted'}"
            )
        return "done"

    async def sleep(seconds):
        slept.append(seconds)

    result = asyncio.run(
        serve_with_retry(start, sleep=sleep, clock=lambda: 0.0, progress=lambda: height[0], first=15, cap=600)
    )
    assert result == "done"
    assert slept == [15, 30, 60]


def test_a_dropped_finalized_subscription_is_chain_unavailable() -> None:
    from app.blockchain.sdk import SdkChainReader

    class Client:
        def blocks(self, finalized=True):
            async def stream():
                raise type("ChainError", (Exception,), {"__module__": "bittensor.result"})("Connection lost")
                yield None

            return stream()

    reader = SdkChainReader.__new__(SdkChainReader)
    reader._client = Client()

    async def pull():
        async for _header in reader.finalized_headers():
            pass

    with pytest.raises(ChainUnavailable, match="Connection lost"):
        asyncio.run(pull())


def test_an_endpoint_policy_refusal_counts_as_chain_unavailable() -> None:
    from app.blockchain.sdk import _is_transport

    RpcConnectionError = type("RpcConnectionError", (Exception,), {"__module__": "bittensor.result"})
    RpcPolicyError = type("RpcPolicyError", (RpcConnectionError,), {"__module__": "bittensor.result"})
    assert _is_transport(RpcPolicyError("Historical work rate limit exceeded"))
    assert _is_transport(RpcConnectionError("closed"))
    assert not _is_transport(ValueError("bad"))
    assert not _is_transport(type("RpcConnectionError", (Exception,), {"__module__": "other"})())


def test_collector_cleanup_cancels_only_the_tasks_it_started() -> None:
    from app.collectors.blocks.service import cancel_spawned

    async def scenario():
        caller = asyncio.ensure_future(asyncio.sleep(30))
        await asyncio.sleep(0)

        async def collector():
            before = asyncio.all_tasks()
            spawned = asyncio.ensure_future(asyncio.sleep(30))
            await asyncio.sleep(0)
            await cancel_spawned(before)
            return spawned

        spawned = await asyncio.ensure_future(collector())
        assert spawned.cancelled()
        assert not caller.done()
        caller.cancel()

    asyncio.run(scenario())


# Graceful shutdown


def test_sigterm_stops_a_worker_with_exit_zero() -> None:
    code = (
        "import asyncio, sys\n"
        "from app.workers.live import run_until_signal\n"
        "async def work():\n"
        "    print('ready', flush=True)\n"
        "    await asyncio.sleep(60)\n"
        "    return 5\n"
        "result = run_until_signal(work())\n"
        "sys.exit(0 if result is None else 3)\n"
    )
    env = {**os.environ, "PYTHONPATH": str(ROOT), "PYTHONDONTWRITEBYTECODE": "1"}
    process = subprocess.Popen([sys.executable, "-c", code], cwd=ROOT, env=env, stdout=subprocess.PIPE, text=True)
    try:
        assert process.stdout.readline().strip() == "ready"
        started = time.monotonic()
        process.send_signal(signal.SIGTERM)
        assert process.wait(timeout=10) == 0
        assert time.monotonic() - started < 5
    finally:
        if process.poll() is None:
            process.kill()


def _service_env_without_file() -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if key != "BTIS_ENV_FILE"}
    env.update({"BTIS_SERVICE": "1", "PYTHONPATH": str(ROOT), "PYTHONDONTWRITEBYTECODE": "1"})
    return env


def _import_refuses_without_env_file(module: str) -> None:
    result = subprocess.run(
        [sys.executable, "-c", f"import {module}"],
        cwd=ROOT,
        env=_service_env_without_file(),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0, module
    assert "BTIS_ENV_FILE" in result.stderr, module


def test_a_service_api_refuses_to_start_without_its_environment_file() -> None:
    _import_refuses_without_env_file("app.api.main")


@pytest.mark.skipif(
    not os.environ.get("BTIS_RESEARCH_DATABASE_URL") and not os.environ.get("BTIS_TEST_DATABASE_URL"),
    reason="app.api.research checks the research database URL before BTIS_ENV_FILE",
)
def test_the_research_service_refuses_to_start_without_its_environment_file() -> None:
    _import_refuses_without_env_file("app.api.research")


# Database: locks, schema revision, backfill jobs, health alerts


def test_an_advisory_lock_admits_one_holder() -> None:
    engine = _engine()
    try:
        with role_lock(engine, "btis_lock_test"):
            with pytest.raises(LockHeld, match="btis_lock_test"):
                with role_lock(engine, "btis_lock_test"):
                    pass
        with role_lock(engine, "btis_lock_test"):
            pass
        assert lock_key("live_blocks") != lock_key("analytics")
    finally:
        engine.dispose()


def test_preflight_refuses_a_schema_behind_the_repository(monkeypatch) -> None:
    url = _database_url()
    _engine().dispose()
    assert svc.check_database(url) == svc.repository_head()
    monkeypatch.setattr(svc, "repository_head", lambda: "9999_future")
    with pytest.raises(ConfigError, match="9999_future"):
        svc.check_database(url)


def test_analytics_skips_its_pass_while_another_holds_the_lock(monkeypatch) -> None:
    from app.workers import analytics

    engine = _engine()
    monkeypatch.setenv("BTIS_DATABASE_URL", os.environ["BTIS_TEST_DATABASE_URL"])
    monkeypatch.delenv("BTIS_SERVICE", raising=False)
    monkeypatch.delenv("BTIS_MODE", raising=False)
    monkeypatch.setattr("app.analytics.publish.publish", lambda session: pytest.fail("the pass ran"))
    try:
        with role_lock(engine, analytics.LOCK):
            assert analytics.main(["--config", str(BASE), "--run"]) == 0
    finally:
        engine.dispose()


class _Flaky(Replay):
    def __init__(self, fail: dict[int, BaseException] | None = None, **kw) -> None:
        super().__init__(**kw)
        self.fail = dict(fail or {})

    async def executing_spec(self, height: int):
        if height in self.fail:
            raise self.fail.pop(height)
        return await super().executing_spec(height)


def _backfill(connection, reader, job_id: int, batch: int = 1) -> CollectionJob:
    return asyncio.run(run_range(reader, connection, job_id, batch=batch, now=datetime(2026, 11, 20, tzinfo=timezone.utc)))


def _job(connection, start: int = FIRST, end: int = LAST) -> int:
    with Session(connection) as session:
        job = range_job(session, start, end)
        session.commit()
        return job.id


def test_a_range_backfill_resumes_from_its_cursor_and_repeats_without_duplicates() -> None:
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            connection.begin_nested()
            _clear_heights(connection, FIRST - 1, LAST + 1)
            job_id = _job(connection)
            paused = _backfill(connection, _Flaky({LAST: ChainUnavailable("socket closed")}), job_id)
            assert (paused.status, paused.cursor) == ("paused", str(LAST))
            assert paused.last_error.startswith("ChainUnavailable")
            assert _job(connection) == job_id
            done = _backfill(connection, Replay(), job_id)
            assert (done.status, done.cursor, done.attempt) == ("completed", str(LAST + 1), 2)
            with Session(connection) as session:
                labels = {
                    row.block_number: row.spec_version
                    for row in session.scalars(select(Block).where(Block.block_number.between(FIRST, LAST)))
                }
                assert labels == {h: s for h, s in EXECUTED_BY.items() if FIRST <= h <= LAST}
                assert _upgrades(session)[:1] == [(9_542_321, 9_542_322, 491, 492, SPEC_NAME, "backfill")]
                point = session.get(CollectionCheckpoint, f"backfill_{job_id}")
                assert (point.last_block, point.spec_version) == (LAST, 492)
            again = _job(connection)
            assert again != job_id
            assert _backfill(connection, Replay(), again, batch=3).status == "completed"
            with Session(connection) as session:
                count = session.scalar(select(func.count()).select_from(Block).where(Block.block_number.between(FIRST, LAST)))
                assert count == 3
                assert len([row for row in _upgrades(session) if row[0] == 9_542_321]) == 1
            transaction.rollback()
    finally:
        engine.dispose()


def test_a_range_backfill_blocks_on_an_unsupported_runtime_or_a_hash_conflict() -> None:
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            connection.begin_nested()
            _clear_heights(connection, FIRST - 1, LAST + 1)
            job_id = _job(connection)
            unsupported = Replay(runtime={9_542_321: {"spec_version": 496, "spec_name": SPEC_NAME}})
            blocked = _backfill(connection, unsupported, job_id)
            assert (blocked.status, blocked.cursor) == ("blocked", str(9_542_321))
            assert blocked.last_error.startswith("RuntimeUnsupported")
            assert _backfill(connection, Replay(), job_id).status == "blocked"

            with Session(connection) as session:
                stored = session.get(Block, FIRST).block_hash
            conflict_id = _job(connection, FIRST, FIRST + 1)
            forged = Replay()
            forged.docs[FIRST]["block"]["hash"] = "0x" + "ab" * 32
            conflict = _backfill(connection, forged, conflict_id)
            assert (conflict.status, conflict.cursor) == ("blocked", str(FIRST))
            assert conflict.last_error == f"QualityError: block {FIRST} is stored with a different hash"
            with Session(connection) as session:
                assert session.get(Block, FIRST).block_hash == stored
                assert session.get(Block, FIRST + 1) is None
            transaction.rollback()
    finally:
        engine.dispose()


def test_a_range_may_not_reach_the_live_stream() -> None:
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            with Session(connection) as session:
                live = session.get(CollectionCheckpoint, "live_blocks")
                if live is None or live.last_block is None:
                    pytest.skip("btis_test has no live checkpoint")
                with pytest.raises(ConfigError, match="live checkpoint"):
                    range_job(session, live.last_block - 10, live.last_block + 1)
                with pytest.raises(ConfigError, match="empty"):
                    range_job(session, 10, 5)
            transaction.rollback()
    finally:
        engine.dispose()


def test_health_alerts_come_from_stored_state() -> None:
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            session = Session(connection)
            point = session.get(CollectionCheckpoint, "live_blocks")
            if point is None or point.updated_at is None:
                pytest.skip("btis_test has no live checkpoint")
            fresh = point.updated_at + timedelta(seconds=20)
            session.add(
                SystemHealth(process="live", sampled_at=fresh - timedelta(seconds=5), chain_connected=True, lag_blocks=0, database_ok=True)
            )
            session.flush()
            names = {alert.name for alert in evaluate(session, now=fresh, disk_free_bytes=500 * 1024**3)}
            assert not names & {"live_heartbeat_stale", "chain_disconnected", "lag", "checkpoint_stalled", "disk_low"}

            late = point.updated_at + timedelta(minutes=5)
            session.add(
                SystemHealth(
                    process="live",
                    sampled_at=late - timedelta(minutes=2),
                    chain_connected=False,
                    lag_blocks=40,
                    database_ok=True,
                    last_error="RuntimeUnsupported: block 9 spec 494",
                )
            )
            session.add(CollectionJob(source="archive", kind="blocks", status="blocked", attempt=1, last_error="QualityError: fork"))
            session.flush()
            names = {alert.name for alert in evaluate(session, now=late, disk_free_bytes=5 * 1024**3)}
            assert {"live_heartbeat_stale", "chain_disconnected", "lag", "runtime_unsupported", "checkpoint_stalled", "job_blocked", "disk_low"} <= names
            session.close()
            transaction.rollback()
    finally:
        engine.dispose()
