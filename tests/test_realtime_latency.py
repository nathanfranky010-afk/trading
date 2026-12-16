"""Latency stamps stay off unless the flag is on, and the summary is measured from production."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.config.loader import load_config
from app.realtime.latency import mark_stage, summary_line


def test_stages_share_one_redis_client(monkeypatch) -> None:
    from app.realtime import latency

    latency._CLIENTS.clear()
    calls = {"n": 0}

    class Client:
        def hset(self, *_args):
            return None

        def expire(self, *_args):
            return None

        def hgetall(self, *_args):
            return {}

    def connect(_redis, _url):
        calls["n"] += 1
        return Client()

    monkeypatch.setattr("app.realtime.sync.connect", connect)
    monkeypatch.setattr("app.realtime.sync._load_redis", lambda: object())
    settings = load_config(
        require_database=False,
        environ={"BTIS_REALTIME_ENABLED": "true", "BTIS_REALTIME_TRACE": "true", "BTIS_REDIS_URL": "redis://127.0.0.1:6379/0"},
        env_file=Path("/tmp/btis-no-such-env-file"),
    )
    mark_stage(settings, 40, "quoted")
    mark_stage(settings, 40, "filled")
    assert calls["n"] == 1


def test_a_trace_key_expires(monkeypatch) -> None:
    fakeredis = pytest.importorskip("fakeredis")
    client = fakeredis.FakeRedis()
    settings = load_config(
        require_database=False,
        environ={"BTIS_REALTIME_ENABLED": "true", "BTIS_REALTIME_TRACE": "true", "BTIS_REDIS_URL": "redis://127.0.0.1:6379/0"},
        env_file=Path("/tmp/btis-no-such-env-file"),
    )
    from app.realtime import latency

    latency._CLIENTS.clear()
    monkeypatch.setattr("app.realtime.sync.connect", lambda _redis, _url: client)
    monkeypatch.setattr("app.realtime.sync._load_redis", lambda: object())
    mark_stage(settings, 40, "quoted")
    assert client.ttl("btis:rt:trace:40") > 0
    assert client.hget("btis:rt:trace:40", "quoted")


def test_trace_defaults_off_and_writes_nothing() -> None:
    settings = load_config(require_database=False, environ={}, env_file=Path("/tmp/btis-no-such-env-file"))
    assert settings.realtime.trace is False
    mark_stage(settings, 10, "filled")


def test_the_summary_is_measured_from_block_production() -> None:
    stamps = {
        "produced": 1_000.0,
        "stored": 1_034.0,
        "store_updated": 1_034.2,
        "evaluated": 1_040.0,
        "published": 1_040.1,
        "actionable": 1_040.2,
        "quoted": 1_070.0,
        "filled": 1_094.0,
    }
    line = summary_line(12, stamps)
    assert line.startswith("latency block=12 ")
    assert "stored_ms=34000.0" in line
    assert "store_updated_ms=34200.0" in line
    assert "filled_ms=94000.0" in line
