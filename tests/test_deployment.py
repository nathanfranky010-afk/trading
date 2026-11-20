"""Deployment files stay offline. The backup script prints pg_dump and does not run it."""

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


def test_backup_dry_run_prints_the_dump_command() -> None:
    script = ROOT / "scripts" / "backup_btis.sh"
    result = subprocess.run([str(script), "btis_test"], check=False, capture_output=True, text=True)
    assert result.returncode == 0
    assert result.stdout.strip() == "pg_dump -Fc --dbname=btis_test"
    assert result.stderr == ""
