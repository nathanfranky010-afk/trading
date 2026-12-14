"""Deployment files stay offline. The backup script dumps only *_test databases."""

import subprocess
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


def test_backup_dumps_only_test_databases(tmp_path) -> None:
    script = ROOT / "scripts" / "backup_btis.sh"
    stub = tmp_path / "bin"
    stub.mkdir()
    dump = stub / "pg_dump"
    dump.write_text(
        "#!/bin/sh\n"
        "out=\n"
        "db=\n"
        "while [ $# -gt 0 ]; do\n"
        "  case \"$1\" in\n"
        "    --file) out=$2; shift 2 ;;\n"
        "    --file=*) out=${1#--file=}; shift ;;\n"
        "    --dbname) db=$2; shift 2 ;;\n"
        "    --dbname=*) db=${1#--dbname=}; shift ;;\n"
        "    *) shift ;;\n"
        "  esac\n"
        "done\n"
        "printf '%s\\n' \"$db\" > \"$out\"\n",
        encoding="utf-8",
    )
    dump.chmod(0o755)
    env = {"PATH": f"{stub}:/usr/bin:/bin", "HOME": str(tmp_path), "BTIS_BACKUP_DIR": str(tmp_path / "backups")}
    refused = subprocess.run([str(script), "btis"], check=False, capture_output=True, text=True, env=env)
    assert refused.returncode == 2
    assert "does not end with _test" in refused.stderr
    result = subprocess.run([str(script), "btis_test"], check=False, capture_output=True, text=True, env=env)
    assert result.returncode == 0, result.stderr
    written = Path(result.stdout.strip())
    assert written.name.startswith("btis_test-")
    assert written.read_text(encoding="utf-8").strip() == "btis_test"
    units = (ROOT / "deployment" / "desktop" / "user").read_text() if False else ""
    for path in (ROOT / "deployment" / "desktop" / "user").iterdir():
        text = path.read_text(encoding="utf-8")
        assert "BTIS_TELEGRAM_BOT_TOKEN=" not in text
        assert "password" not in text.lower()
        units += text
    assert "EnvironmentFile=/home/nathan/.config/btis/btis.env" in units
