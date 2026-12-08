"""Desktop systemd units stay off the production set and name the required settings."""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DESKTOP = ROOT / "deployment" / "desktop"
UNITS = {
    "btis-desktop-live.service": {
        "exec": "app.workers.live --collect",
        "nice": False,
        "memory": False,
        "after_live": False,
        "after_strategies": False,
    },
    "btis-desktop-analytics.service": {
        "exec": "app.workers.analytics --follow",
        "nice": True,
        "memory": True,
        "after_live": True,
        "after_strategies": False,
    },
    "btis-desktop-strategies.service": {
        "exec": "app.workers.strategies --follow",
        "nice": True,
        "memory": False,
        "after_live": True,
        "after_strategies": False,
    },
    "btis-desktop-paper.service": {
        "exec": "deployment/desktop/paper-exec.sh",
        "nice": True,
        "memory": False,
        "after_live": True,
        "after_strategies": True,
    },
    "btis-desktop-research.service": {
        "exec": "uvicorn app.api.research:app --host 127.0.0.1 --port 8766",
        "nice": False,
        "memory": False,
        "after_live": False,
        "after_strategies": False,
    },
}


def _text(name: str) -> str:
    return (DESKTOP / name).read_text()


def test_desktop_units_are_separate_from_production() -> None:
    production = list((ROOT / "deployment" / "systemd").glob("*.service"))
    assert production
    assert not any(path.name.startswith("btis-desktop-") for path in production)
    assert (DESKTOP / "btis-desktop.target").is_file()


def test_each_desktop_service_has_the_launcher_contract() -> None:
    for name, expect in UNITS.items():
        text = _text(name)
        assert "User=nathan" in text, name
        assert "Group=nathan" in text, name
        assert "WorkingDirectory=/home/nathan/Documents/Trading" in text, name
        assert "EnvironmentFile=/home/nathan/.config/btis/btis.env" in text, name
        assert "BTIS_ENV_FILE=/home/nathan/.config/btis/btis.env" in text, name
        assert "BTIS_SERVICE=1" in text and "PYTHONUNBUFFERED=1" in text, name
        assert expect["exec"] in text, name
        assert "Restart=on-failure" in text and "RestartSec=15" in text, name
        assert "RestartPreventExitStatus=65 78 79" in text, name
        assert "StartLimitIntervalSec=600" in text and "StartLimitBurst=5" in text, name
        assert "After=network-online.target postgresql.service" in text, name
        assert "Wants=network-online.target" in text, name
        assert "Requires=postgresql.service" not in text, name
        assert "StandardError=inherit" in text, name
        assert f"StandardOutput=append:/home/nathan/.local/state/btis/{name.removeprefix('btis-desktop-').removesuffix('.service')}.log" in text
        assert "WantedBy=btis-desktop.target" in text, name
        assert "PartOf=btis-desktop.target" in text, name
        if expect["nice"]:
            assert "Nice=10" in text and "IOSchedulingClass=idle" in text, name
        else:
            assert "Nice=" not in text, name
        if expect["memory"]:
            assert "MemoryMax=12G" in text and "MemorySwapMax=2G" in text, name
        if expect["after_live"]:
            assert "btis-desktop-live.service" in text, name
        if expect["after_strategies"]:
            assert "btis-desktop-strategies.service" in text, name
            assert "Requires=btis-desktop-strategies.service" not in text, name


def test_the_target_starts_every_desktop_service_from_multi_user() -> None:
    text = _text("btis-desktop.target")
    for name in UNITS:
        assert name in text
    assert "WantedBy=multi-user.target" in text
    assert "User=" not in text


def test_install_refuses_a_database_that_is_not_a_test_database(tmp_path: Path) -> None:
    script = DESKTOP / "install-services.sh"
    env = tmp_path / "btis.env"
    account = tmp_path / "paper-account"
    env.write_text("BTIS_MODE=test\nBTIS_DATABASE_URL=postgresql+psycopg://u@127.0.0.1/btis_test\n")
    account.write_text("paper\n")
    os.chmod(env, stat.S_IRUSR | stat.S_IWUSR)
    env_ok = {**os.environ, "BTIS_DESKTOP_ENV_FILE": str(env), "BTIS_DESKTOP_ACCOUNT_FILE": str(account)}
    accepted = subprocess.run([script, "--check-only"], env=env_ok, capture_output=True, text=True, check=False)
    assert accepted.returncode == 0, accepted.stderr
    assert "btis_test" not in accepted.stdout
    assert "postgresql" not in accepted.stdout

    env.write_text("BTIS_DATABASE_URL=postgresql+psycopg://u@127.0.0.1/btis\n")
    os.chmod(env, stat.S_IRUSR | stat.S_IWUSR)
    refused = subprocess.run([script, "--check-only"], env=env_ok, capture_output=True, text=True, check=False)
    assert refused.returncode != 0
    assert "btis" in refused.stderr
    assert "postgresql" not in refused.stderr
    assert "CHANGE_ME" not in refused.stderr

    env.write_text("export BTIS_DATABASE_URL=postgresql+psycopg://u@127.0.0.1/btis_test\n")
    os.chmod(env, stat.S_IRUSR | stat.S_IWUSR)
    shell = subprocess.run([script, "--check-only"], env=env_ok, capture_output=True, text=True, check=False)
    assert shell.returncode != 0
    assert "KEY=VALUE" in shell.stderr


def test_reboot_launchers_are_commented_and_partitions_stays() -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location("comment_reboot", DESKTOP / "comment_reboot.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monthly = "@monthly BTIS_MIGRATE_DATABASE_URL=postgresql://btis_migrate@127.0.0.1:5432/btis_test $HOME/.config/btis/partitions.sh\n"
    reboot = [
        "@reboot $HOME/.config/btis/live-collector.sh\n",
        "@reboot $HOME/.config/btis/analytics.sh\n",
        "@reboot $HOME/.config/btis/strategies.sh\n",
        "@reboot $HOME/.config/btis/paper.sh\n",
        "@reboot $HOME/.config/btis/research.sh\n",
    ]
    workers = [
        "@reboot /usr/bin/python -m app.workers.live --collect\n",
        "@reboot /usr/bin/python -m app.workers.analytics --follow\n",
        "@reboot /usr/bin/python -m app.workers.strategies --follow\n",
        "@reboot /usr/bin/python -m app.workers.paper --follow --account paper\n",
        "@reboot /usr/bin/python -m uvicorn app.api.research:app --host 127.0.0.1 --port 8766\n",
    ]
    other = "@reboot echo leave-this\n"
    rewritten, changed = module.comment_launchers([monthly, *reboot, *workers, other])
    assert rewritten[0] == monthly
    assert changed == len(reboot) + len(workers)
    for line in rewritten[1:-1]:
        assert line.startswith("# btis-desktop:")
        assert "\n# @reboot " in line
    assert rewritten[-1] == other
    assert "partitions.sh" not in "".join(rewritten[1:])


def test_install_script_does_not_print_the_environment_file() -> None:
    text = (DESKTOP / "install-services.sh").read_text()
    assert "cat \"$env_file\"" not in text
    assert "echo \"$text\"" not in text
    uninstall = (DESKTOP / "uninstall-services.sh").read_text()
    assert "disable --now" in uninstall
    assert "/home/nathan/.config/btis/" in uninstall


@pytest.mark.skipif(shutil.which("systemd-analyze") is None, reason="systemd-analyze is not installed")
def test_desktop_units_pass_systemd_analyze_verify(tmp_path: Path) -> None:
    for path in DESKTOP.glob("btis-desktop-*"):
        target = tmp_path / path.name
        lines = []
        for line in path.read_text().splitlines():
            if line.startswith("ExecStart=") and not Path(line.split("=", 1)[1].split()[0]).is_file():
                lines.append("ExecStart=/bin/true")
            else:
                lines.append(line)
        target.write_text("\n".join(lines) + "\n")
    names = sorted(str(path) for path in tmp_path.iterdir())
    result = subprocess.run(["systemd-analyze", "verify", "--man=no", *names], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr


@pytest.mark.skipif(shutil.which("shellcheck") is None, reason="shellcheck is not installed")
def test_desktop_scripts_pass_shellcheck() -> None:
    scripts = sorted(DESKTOP.glob("*.sh"))
    result = subprocess.run(["shellcheck", *map(str, scripts)], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stdout + result.stderr
