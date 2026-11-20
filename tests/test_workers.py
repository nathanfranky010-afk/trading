import sys
from pathlib import Path

import pytest

from app.config.loader import project_root
from app.core.errors import ConfigError
from app.workers.analytics import main as analytics_main
from app.workers.backfill import main as backfill_main
from app.workers.live import main as live_main
from app.workers.strategies import main as strategies_main

BASE = project_root() / "config" / "base.yaml"
MISSING_ENV = Path("/tmp/btis-no-such-env-file")


@pytest.mark.parametrize("entry", [live_main, backfill_main, analytics_main, strategies_main])
def test_help_exits_before_config(entry, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BTIS_DATABASE_URL", raising=False)
    with pytest.raises(SystemExit) as caught:
        entry(["--help"])
    assert caught.value.code == 0


@pytest.mark.parametrize("entry", [live_main, backfill_main, analytics_main, strategies_main])
def test_missing_database_url_fails(entry, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BTIS_DATABASE_URL", raising=False)
    monkeypatch.setenv("BTIS_ENV_FILE", str(MISSING_ENV))
    with pytest.raises(ConfigError, match="BTIS_DATABASE_URL"):
        entry(["--config", str(BASE)])


def test_live_accepts_config_without_importing_the_sdk(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BTIS_DATABASE_URL", raising=False)
    monkeypatch.setenv("BTIS_DATABASE_URL", "postgresql://btis_writer@127.0.0.1:5432/btis")
    monkeypatch.setenv("BTIS_ENV_FILE", str(MISSING_ENV))
    assert live_main(["--config", str(BASE)]) == 0
    assert "bittensor" not in sys.modules
