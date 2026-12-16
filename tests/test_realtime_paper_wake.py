"""Paper wakes on a signal notice and does not fill from a quote before the decision."""

from __future__ import annotations

from pathlib import Path

from app.config.loader import load_config
from app.realtime.paper_wake import quote_follows_decision
from app.workers.paper import follow_loop


def test_a_quote_before_the_decision_is_not_a_fill() -> None:
    assert quote_follows_decision(10, 10) is True
    assert quote_follows_decision(12, 10) is True
    assert quote_follows_decision(9, 10) is False


def test_paper_on_signal_defaults_off() -> None:
    settings = load_config(require_database=False, environ={}, env_file=Path("/tmp/btis-no-such-env-file"))
    assert settings.realtime.paper_on_signal is False


def test_announce_reads_the_redis_url_from_settings(monkeypatch) -> None:
    seen = {}

    def connect(_redis, url):
        seen["url"] = url

        class Client:
            def publish(self, channel, message):
                seen["channel"] = channel
                seen["message"] = message

        return Client()

    monkeypatch.setattr("app.realtime.sync.connect", connect)
    monkeypatch.setattr("app.realtime.sync._load_redis", lambda: object())
    settings = load_config(
        require_database=False,
        environ={
            "BTIS_REALTIME_ENABLED": "true",
            "BTIS_REALTIME_PAPER_ON_SIGNAL": "true",
            "BTIS_REDIS_URL": "redis://127.0.0.1:6379/0",
        },
        env_file=Path("/tmp/btis-no-such-env-file"),
    )
    from app.realtime.paper_wake import announce_signal

    announce_signal(settings, "sig", 40)
    assert seen["url"] == "redis://127.0.0.1:6379/0"
    assert "40" in seen["message"]


def test_a_failed_wait_falls_back_to_the_interval() -> None:
    seen = []
    flags = {"stop": False}

    def wait(_interval: float) -> None:
        raise ConnectionError("redis down")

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


def test_a_signal_notice_runs_the_pass_without_the_sleep() -> None:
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
