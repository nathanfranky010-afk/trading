"""The desktop report is observation only; missing source coverage never proves zero activity."""

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.core.errors import ConfigError
from app.monitoring import daily, desktop
from app.monitoring.daily_data import differences, finalized_head, reading
from app.monitoring.daily_paper import whole

START = datetime(2025, 9, 2, tzinfo=timezone.utc)
DAY = timedelta(days=1)


def test_completed_days_only_and_guard_before_connect(monkeypatch):
    def no_engine(*args, **kwargs):
        pytest.fail("should reject before opening a connection")

    monkeypatch.setattr(daily, "create_engine", no_engine)
    with pytest.raises(ConfigError), daily.read_session("postgresql+psycopg://localhost/btis"):
        pass
    with pytest.raises(ConfigError), daily.read_session("sqlite:///bad_test"):
        pass
    with pytest.raises(ValueError, match="completed UTC day"):
        daily.build_report(START.date(), 1, None, observed_at=START)
    with pytest.raises(ValueError, match="monitoring threshold"):
        daily.build_report(START.date(), 1, None, observed_at=START + DAY, concentration_bps=10_001)


def test_integer_amounts_no_float_or_nonfinite_coercion():
    assert whole(Decimal("100000000000000000000000000000001")) == 10**32 + 1
    for invalid in (Decimal("NaN"), Decimal("Infinity"), Decimal("-1"), Decimal("1.5"), True, 1.0):
        assert whole(invalid) is None
    assert whole(Decimal("0")) == 0


def test_only_fresh_connected_sample_can_supply_finalized_head():
    sample = SimpleNamespace(sampled_at=START, chain_connected=True, last_error=None, database_ok=True, finalized_height=17)
    assert finalized_head(sample, START + timedelta(seconds=90)) == 17
    assert finalized_head(sample, START + timedelta(seconds=91)) is None
    assert finalized_head(sample, START - timedelta(seconds=1)) is None
    sample.chain_connected = False
    assert finalized_head(sample, START) is None


def test_systemd_calls_allowlisted_read_properties_and_never_treat_missing_as_inactive(monkeypatch):
    commands = []

    def observe(args, **kwargs):
        commands.append(args)
        if "live" in args[-1]:
            return SimpleNamespace(returncode=0, stdout="LoadState=loaded\nActiveState=active\nActiveEnterTimestampMonotonic=1000000\nNRestarts=0")
        if "paper" in args[-1]:
            return SimpleNamespace(returncode=0, stdout="LoadState=not-found\nActiveState=inactive\nNRestarts=0")
        raise OSError("unavailable")

    monkeypatch.setattr(desktop.subprocess, "run", observe)
    monkeypatch.setattr(desktop, "monotonic_ns", lambda: 6_000_000_000)
    statuses = desktop.host_status()
    assert len(commands) == 5 and {command[-1] for command in commands} == set(statuses)
    assert all(cmd[:3] == ["systemctl", "show", "--no-pager"] and len(cmd) == 5 for cmd in commands)
    live = statuses["btis-desktop-live.service"]
    assert (live["active_state"], live["uptime_seconds"], live["restart_count"]) == ("active", 5, 0)
    for role in ("paper", "research"):
        assert statuses[f"btis-desktop-{role}.service"]["restart_count"] is None
        assert statuses[f"btis-desktop-{role}.service"]["active_state"] is None


def test_error_redaction_and_recovery_cross_midnight(tmp_path):
    events = [
        (-60, "INFO", "evaluated", "", None),
        (-20, "INFO", "retry", "database unavailable; retrying once", None),
        (-10, "ERROR", "retry", "redacted connection details", "DatabaseUnavailable"),
        (10, "INFO", "up_to_date", "credentials-do-not-copy", None),
        (15, "ERROR", None, "deadlock detected", "OperationalError"),
        (86400, "ERROR", None, "not in either day", "DatabaseUnavailable"),
    ]
    lines = [json.dumps({"ts": (START + timedelta(seconds=s)).isoformat(), "level": level, "status": status,
                         "process": "strategies", "message": msg, "error_class": err}) for s, level, status, msg, err in events]
    (tmp_path / "strategies.log").write_text("\n".join(lines))
    prior, current = desktop.service_periods(tmp_path, "strategies", START - DAY, START, START + DAY)
    assert prior["observed_db_failures"] == 2 and prior["open_db_failure_since"] is not None
    assert current["observed_db_failures"] == 0 and current["open_db_failure_since"] is None
    assert current["db_recoveries"][0]["lines"] == [2, 4]
    assert current["longest_observed_recovery_seconds"] == 30
    assert current["observed_errors"] == current["observed_exceptions"] == 1
    assert current["last_successful_heartbeat"]["line"] == 4
    assert "credentials-do-not-copy" not in json.dumps(current)


def test_silent_missing_and_untimed_logs_are_not_healthy_zeros(tmp_path):
    malformed = json.dumps({"process": "research", "ts": START.isoformat(), "level": "INFO", "status": ["bad"]})
    for content in (None, "", 'INFO: 127.0.0.1 "GET / HTTP/1.1" 200 OK', "null\n[]\n{}", malformed):
        if content is not None:
            (tmp_path / "research.log").write_text(content)
        periods = desktop.service_periods(tmp_path, "research", START - DAY, START, START + DAY)
        assert all(p["observed_errors"] is None and p["last_successful_heartbeat"] is None for p in periods)


def test_unavailable_sources_still_produce_report_without_leaking_driver_errors(monkeypatch, tmp_path, capsys):
    def unavailable():
        raise ConfigError("fixture-credential-should-not-leak")

    monkeypatch.setattr(daily, "live_read_database_url", unavailable)
    monkeypatch.setattr(daily, "paper_database_url", unavailable)
    monkeypatch.setattr(daily, "host_status", lambda: {})
    assert daily.main(["--account-id", "7", "--date", START.date().isoformat(), "--log-dir", str(tmp_path),
                       "--output-dir", str(tmp_path)]) == 1
    paths = list(tmp_path.glob("btis-daily-*.json"))
    assert len(paths) == 1 and str(paths[0]) in capsys.readouterr().out
    report = json.loads(paths[0].read_text())
    assert "fixture-credential" not in json.dumps(report)
    assert report["execution_enabled"] is False
    assert set(report["current"]["services"]) == {f"btis-desktop-{role}.service" for role in desktop.UNITS}
    assert {alert["state"] for alert in report["current"]["alerts"].values()} == {"unknown"}
    assert report["current"]["paper"]["status"] == "source_unavailable"
    with pytest.raises(FileExistsError):
        daily.save_report(report, tmp_path)
    assert list(tmp_path.iterdir()) == paths


def test_deltas_keep_missing_one_sided_and_non_numeric_values_unknown():
    assert differences({"pnl": reading(-1, "a"), "p": reading(None, "a"), "only": reading(9, "a")},
                       {"pnl": reading(4, "b"), "p": reading(3, "b")}) == {"pnl": -5, "p": None, "only": None}
