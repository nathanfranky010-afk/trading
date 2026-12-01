import signal
import subprocess
import sys
from pathlib import Path

import pytest

from app.config.loader import project_root
from app.core.errors import ConfigError
from app.workers.analytics import main as analytics_main
from app.workers.backfill import main as backfill_main
from app.workers.live import main as live_main
from app.workers.schedule import run_scheduled, stop_handler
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


def test_worker_modules_call_main_and_paper_help_runs() -> None:
    missing = []
    for path in (project_root() / "app" / "workers").glob("*.py"):
        text = path.read_text(encoding="utf-8")
        if "def main(" not in text:
            continue
        if 'if __name__ == "__main__":' not in text:
            missing.append(path.name)
    assert missing == []
    result = subprocess.run(
        [sys.executable, "-m", "app.workers.paper", "--help"],
        cwd=project_root(),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert "--follow" in result.stdout
    assert result.stderr == ""


def test_an_unset_interval_runs_one_pass_and_does_not_sleep() -> None:
    calls = []

    def once() -> None:
        calls.append(1)

    def sleep(_seconds: float) -> None:
        raise AssertionError("slept")

    assert run_scheduled(once, None, sleep=sleep, stop=lambda: False) == 0
    assert calls == [1]


def test_a_set_interval_runs_again_after_the_wait_and_stops() -> None:
    state = {"passes": 0, "slept": 0.0}

    def once() -> None:
        state["passes"] += 1

    def sleep(seconds: float) -> None:
        state["slept"] += seconds

    def stop() -> bool:
        return state["passes"] >= 2 and state["slept"] >= 5

    assert run_scheduled(once, 5, sleep=sleep, stop=stop) == 0
    assert state == {"passes": 2, "slept": 5.0}


def test_sigterm_raises_instead_of_being_ignored() -> None:
    marked = {}
    with pytest.raises(KeyboardInterrupt):
        stop_handler(lambda: marked.setdefault("stopped", True))(signal.SIGTERM, None)
    assert marked["stopped"] is True


def test_live_accepts_config_without_importing_the_sdk(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BTIS_DATABASE_URL", raising=False)
    monkeypatch.setenv("BTIS_DATABASE_URL", "postgresql://btis_writer@127.0.0.1:5432/btis")
    monkeypatch.setenv("BTIS_ENV_FILE", str(MISSING_ENV))
    assert live_main(["--config", str(BASE)]) == 0
    assert "bittensor" not in sys.modules
