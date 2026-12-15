"""Deployment files stay offline. The backup script dumps only *_test databases."""

import json
import os
import signal
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_units_bind_the_api_locally_and_collect_explicitly() -> None:
    units = ROOT / "deployment" / "systemd"
    live = (units / "btis-live.service").read_text()
    api = (units / "btis-api.service").read_text()
    assert "--collect" in live
    assert "--host 127.0.0.1" in api
    for path in units.glob("*.service"):
        text = path.read_text()
        assert "User=root" not in text
        assert "password" not in text.lower()


def test_named_packages_export_the_existing_functions() -> None:
    from app.analytics.anomalies import percent_change
    from app.collectors.market import MarketStateReader
    from app.features import sma

    assert percent_change(None, 1) is None
    assert sma([1, 2, 3], 5) is None
    assert MarketStateReader.__name__ == "MarketStateReader"


def test_monitor_message_uses_the_env_and_does_not_echo_the_token() -> None:
    from app.monitoring.notify import send_monitor_message

    seen = {}

    def post(token, chat_id, text):
        seen["token"] = token
        seen["text"] = text

    assert send_monitor_message("BTIS health: disk_low", environ={"BTIS_TELEGRAM_BOT_TOKEN": "secret-token", "BTIS_TELEGRAM_CHAT_ID": "1"}, post=post)
    assert seen["token"] == "secret-token"
    assert "secret-token" not in seen["text"]
    assert send_monitor_message("hello", environ={}) is False


def test_alerts_send_once_then_hourly_and_once_on_recovery(tmp_path) -> None:
    from datetime import datetime, timedelta, timezone

    from app.monitoring.notify import announce

    sent = []
    state = tmp_path / "monitor-notify.json"
    start = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)

    def post(_token, _chat, text):
        sent.append(text)

    env = {"BTIS_TELEGRAM_BOT_TOKEN": "secret-token", "BTIS_TELEGRAM_CHAT_ID": "1"}
    assert announce("health", ["disk_low"], prefix="BTIS health", now=start, state_path=state, environ=env, post=post)
    assert announce("health", ["disk_low"], prefix="BTIS health", now=start + timedelta(minutes=5), state_path=state, environ=env, post=post) is False
    assert announce("health", ["disk_low", "lag"], prefix="BTIS health", now=start + timedelta(minutes=10), state_path=state, environ=env, post=post) is False
    assert announce("health", ["disk_low", "lag"], prefix="BTIS health", now=start + timedelta(hours=1), state_path=state, environ=env, post=post)
    assert announce("health", [], prefix="BTIS health", now=start + timedelta(hours=1, minutes=5), state_path=state, environ=env, post=post)
    assert announce("health", [], prefix="BTIS health", now=start + timedelta(hours=2), state_path=state, environ=env, post=post) is False
    assert sent == [
        "BTIS health: disk_low",
        "BTIS health: disk_low, lag",
        "BTIS health: recovered",
    ]
    assert "secret-token" not in state.read_text(encoding="utf-8")


def test_daily_without_an_account_id_skips_paper_with_a_warning(tmp_path, monkeypatch, capsys) -> None:
    from app.monitoring import daily

    monkeypatch.setattr(daily, "discover_paper_account", lambda: None)
    def unavailable():
        raise daily.ConfigError("hidden")

    monkeypatch.setattr(daily, "live_read_database_url", unavailable)
    monkeypatch.setattr(daily, "host_status", lambda: {})
    monkeypatch.delenv("BTIS_PAPER_ACCOUNT_ID", raising=False)
    code = daily.main(["--date", "2026-12-13", "--log-dir", str(tmp_path), "--output-dir", str(tmp_path)])
    captured = capsys.readouterr()
    assert code == 1
    assert "no active paper account" in captured.err
    assert "BTIS_PAPER_ACCOUNT_ID is required" not in captured.err
    report = json.loads(next(tmp_path.glob("btis-daily-*.json")).read_text())
    assert report["account_id"] is None
    assert report["sources"]["paper"]["status"] == "skipped"
    assert report["current"]["paper"]["status"] == "skipped"


def _pg_dump_stub(path: Path, *, fail: bool = False) -> None:
    path.write_text(
        "#!/bin/sh\n"
        "out=\n"
        "args=\n"
        "while [ $# -gt 0 ]; do\n"
        "  args=\"$args $1\"\n"
        "  case \"$1\" in\n"
        "    --file) out=$2; shift 2 ;;\n"
        "    --file=*) out=${1#--file=}; shift ;;\n"
        "    *) shift ;;\n"
        "  esac\n"
        "done\n"
        "mark=no-passfile\n"
        "if [ -n \"${PGPASSFILE:-}\" ] && [ \"$(stat -c %a \"$PGPASSFILE\")\" = \"600\" ]; then\n"
        "  if grep -q 'do-not-print' \"$PGPASSFILE\"; then mark=passfile-mode-600; fi\n"
        "fi\n"
        "case \"$args\" in\n"
        "  *do-not-print*) mark=argv-leak ;;\n"
        "esac\n"
        "printf '%s\\n%s\\n' \"$mark\" \"$args\" > \"$out\"\n"
        "printf 'during-dump-mode-%s\\n' \"$(stat -c %a \"$out\")\" >> \"$out\"\n"
        + ("exit 1\n" if fail else ""),
        encoding="utf-8",
    )
    path.chmod(0o755)


def test_backup_dumps_only_test_databases(tmp_path) -> None:
    script = ROOT / "scripts" / "backup_btis.sh"
    stub = tmp_path / "bin"
    stub.mkdir()
    _pg_dump_stub(stub / "pg_dump")
    backup = tmp_path / "backups"
    for index in range(8):
        old = backup / f"btis_test-2020010{index}T000000Z.dump"
        old.parent.mkdir(parents=True, exist_ok=True)
        old.write_text("old", encoding="utf-8")
        os.utime(old, (index + 1, index + 1))
    env = {
        "PATH": f"{stub}:/usr/bin:/bin",
        "HOME": str(tmp_path),
        "BTIS_BACKUP_DIR": str(backup),
        "BTIS_BACKUP_DATABASE_URL": "postgresql+psycopg://backup:do-not-print@127.0.0.1:5432/ignored",
        "XDG_RUNTIME_DIR": str(tmp_path / "run"),
    }
    (tmp_path / "run").mkdir()
    missing = subprocess.run([str(script), "btis_test"], check=False, capture_output=True, text=True,
                             env={key: value for key, value in env.items() if key != "BTIS_BACKUP_DATABASE_URL"})
    assert missing.returncode == 2
    assert "BTIS_BACKUP_DATABASE_URL is required" in missing.stderr
    assert "do-not-print" not in missing.stderr
    refused = subprocess.run([str(script), "btis"], check=False, capture_output=True, text=True, env=env)
    assert refused.returncode == 2
    assert "does not end with _test" in refused.stderr
    assert "do-not-print" not in refused.stdout and "do-not-print" not in refused.stderr
    result = subprocess.run([str(script), "btis_test"], check=False, capture_output=True, text=True, env=env)
    assert result.returncode == 0, result.stderr
    assert "do-not-print" not in result.stdout and "do-not-print" not in result.stderr
    written = Path(result.stdout.strip())
    assert written.name.startswith("btis_test-") and written.suffix == ".dump"
    recorded = written.read_text(encoding="utf-8")
    assert "passfile-mode-600" in recorded
    assert "during-dump-mode-600" in recorded
    assert "--dbname btis_test" in recorded
    assert "--host 127.0.0.1" in recorded
    assert "--port 5432" in recorded
    assert "--username backup" in recorded
    assert "do-not-print" not in recorded
    assert "postgresql" not in recorded
    assert (written.stat().st_mode & 0o777) == 0o600
    assert list(backup.glob("*.partial")) == []
    assert list((tmp_path / "run").glob("btis-backup-pgpass.*")) == []
    kept = sorted(backup.glob("btis_test-*.dump"))
    assert len(kept) == 7
    assert written in kept
    assert "source " not in (ROOT / "scripts" / "backup_btis.sh").read_text(encoding="utf-8")
    units = (ROOT / "deployment" / "desktop" / "user").read_text() if False else ""
    for path in (ROOT / "deployment" / "desktop" / "user").iterdir():
        text = path.read_text(encoding="utf-8")
        assert "BTIS_TELEGRAM_BOT_TOKEN=" not in text
        assert "password" not in text.lower()
        units += text
    assert "EnvironmentFile=/home/nathan/.config/btis/btis.env" in units


def test_a_failed_dump_leaves_no_partial_file(tmp_path) -> None:
    script = ROOT / "scripts" / "backup_btis.sh"
    stub = tmp_path / "bin"
    stub.mkdir()
    _pg_dump_stub(stub / "pg_dump", fail=True)
    backup = tmp_path / "backups"
    env = {
        "PATH": f"{stub}:/usr/bin:/bin",
        "HOME": str(tmp_path),
        "BTIS_BACKUP_DIR": str(backup),
        "BTIS_BACKUP_DATABASE_URL": "postgresql://backup:do-not-print@127.0.0.1/btis_test",
    }
    failed = subprocess.run([str(script), "btis_test"], check=False, capture_output=True, text=True, env=env)
    assert failed.returncode != 0
    assert "do-not-print" not in failed.stdout and "do-not-print" not in failed.stderr
    assert list(backup.glob("*")) == []


def test_backup_signal_removes_the_partial_and_the_passfile(tmp_path) -> None:
    script = ROOT / "scripts" / "backup_btis.sh"
    stub = tmp_path / "bin"
    stub.mkdir()
    dump = stub / "pg_dump"
    dump.write_text(
        "#!/bin/sh\n"
        "out=\n"
        "while [ $# -gt 0 ]; do\n"
        "  case \"$1\" in\n"
        "    --file) out=$2; shift 2 ;;\n"
        "    *) shift ;;\n"
        "  esac\n"
        "done\n"
        "printf x > \"$out\"\n"
        "printf '%s\\n' \"$PGPASSFILE\" > \"$BTIS_BACKUP_DIR/pass\"\n"
        "printf '%s\\n' \"$out\" > \"$BTIS_BACKUP_DIR/partial\"\n"
        "sleep 30\n",
        encoding="utf-8",
    )
    dump.chmod(0o755)
    backup = tmp_path / "backups"
    runtime = tmp_path / "run"
    runtime.mkdir()
    env = {
        "PATH": f"{stub}:/usr/bin:/bin",
        "HOME": str(tmp_path),
        "BTIS_BACKUP_DIR": str(backup),
        "BTIS_BACKUP_DATABASE_URL": "postgresql://backup:do-not-print@127.0.0.1/btis_test",
        "XDG_RUNTIME_DIR": str(runtime),
    }
    proc = subprocess.Popen([str(script), "btis_test"], env=env)
    partial = None
    passfile = None
    for _ in range(50):
        marker = backup / "partial"
        if marker.is_file() and (backup / "pass").is_file():
            partial = Path(marker.read_text(encoding="utf-8").strip())
            passfile = Path((backup / "pass").read_text(encoding="utf-8").strip())
            break
        time.sleep(0.05)
    assert partial is not None and partial.is_file()
    assert passfile is not None and passfile.is_file()
    proc.send_signal(signal.SIGTERM)
    proc.wait(timeout=5)
    assert proc.returncode != 0
    assert not partial.exists()
    assert not passfile.exists()
    assert "do-not-print" not in partial.name
