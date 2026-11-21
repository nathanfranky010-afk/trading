"""Startup checks and exit codes for workers run by systemd.

Exit codes match `RestartPreventExitStatus` in deployment/systemd: 78 and 79 do not restart.
"""

from __future__ import annotations

import logging
import os
import stat
import sys
from pathlib import Path
from typing import Callable

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError, ProgrammingError
from sqlalchemy.pool import NullPool

from app.config.loader import project_root
from app.config.settings import Settings
from app.core.errors import (
    ChainUnavailable,
    ConfigError,
    DatabaseUnavailable,
    LockHeld,
    QualityError,
    RuntimeUnsupported,
)

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_DATA = 65
EXIT_TEMPORARY = 75
EXIT_CONFIG = 78
EXIT_RUNTIME = 79
CONNECT_TIMEOUT_SECONDS = 5

log = logging.getLogger("btis.workers")


def exit_code(exc: BaseException) -> int:
    if isinstance(exc, ConfigError):
        return EXIT_CONFIG
    if isinstance(exc, RuntimeUnsupported):
        return EXIT_RUNTIME
    if isinstance(exc, QualityError):
        return EXIT_DATA
    if isinstance(exc, (ChainUnavailable, DatabaseUnavailable, LockHeld, OperationalError, OSError, TimeoutError)):
        return EXIT_TEMPORARY
    return EXIT_FAILED


def run_service(process: str, main: Callable[[list[str] | None], int], argv: list[str] | None = None) -> int:
    """Run `main` and turn its error into the exit code systemd acts on. The message is logged without a traceback."""
    try:
        return main(argv)
    except KeyboardInterrupt:
        log.info("stopped", extra={"process_role": process, "exit_code": EXIT_OK})
        return EXIT_OK
    except Exception as exc:
        code = exit_code(exc)
        _ensure_logging(process)
        log.error(
            "%s: %s", type(exc).__name__, exc, extra={"process_role": process, "exit_code": code, "error_class": type(exc).__name__}
        )
        return code


def _ensure_logging(process: str) -> None:
    from app.core.logging import configure_logging, is_configured

    if not is_configured():
        configure_logging("INFO", process)


def service_env_file(environ: dict[str, str] | None = None) -> Path:
    """A service names its environment file. The project `.env` and group- or world-readable files are refused."""
    env = os.environ if environ is None else environ
    named = env.get("BTIS_ENV_FILE", "").strip()
    if not named:
        raise ConfigError("BTIS_ENV_FILE must name the service environment file")
    path = Path(named).resolve()
    if path == (project_root() / ".env").resolve():
        raise ConfigError("services must not read the project .env; use /etc/btis/btis.env")
    if not path.is_file():
        raise ConfigError(f"environment file not found: {path}")
    mode = path.stat().st_mode
    if mode & (stat.S_IRWXG | stat.S_IRWXO):
        raise ConfigError(f"{path} must be readable by its owner only (chmod 600)")
    return path


def check_mode(settings: Settings, *urls: str | None, service: bool = True) -> str:
    """Test mode accepts only *_test databases. Production needs BTIS_PRODUCTION_APPROVED=yes.

    A service must set BTIS_MODE. A manual run without it is held to test mode.
    """
    mode = settings.mode
    if mode is None:
        if service:
            raise ConfigError("BTIS_MODE must be test or production")
        mode = "test"
    names = [make_url(url).database or "" for url in urls if url]
    if not names:
        raise ConfigError("no database URL is configured")
    if mode == "test":
        wrong = [name for name in names if not name.endswith("_test")]
        if wrong:
            raise ConfigError(f"test mode refuses database {wrong[0]!r}; its name must end in _test")
        return "test"
    if not settings.production_approved:
        raise ConfigError("production mode needs BTIS_PRODUCTION_APPROVED=yes in the environment file")
    test_names = [name for name in names if name.endswith("_test")]
    if test_names:
        raise ConfigError(f"production mode refuses test database {test_names[0]!r}")
    return "production"


def check_database(url: str) -> str:
    """`SELECT 1` and the Alembic revision. Nothing is written. A behind schema is a configuration error."""
    engine = create_engine(url, poolclass=NullPool, connect_args={"connect_timeout": CONNECT_TIMEOUT_SECONDS})
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("SELECT 1")
            revision = connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalar()
    except OperationalError as exc:
        raise DatabaseUnavailable(f"database {make_url(url).database!r} is unreachable: {type(exc.orig).__name__}") from exc
    except ProgrammingError as exc:
        raise ConfigError(f"database {make_url(url).database!r} has no readable alembic_version; run the migrations") from exc
    finally:
        engine.dispose()
    head = repository_head()
    if revision != head:
        raise ConfigError(f"database {make_url(url).database!r} is at revision {revision}, the repository head is {head}")
    return revision


def repository_head() -> str:
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    return ScriptDirectory.from_config(cfg).get_current_head()


def preflight(settings: Settings, *, service: bool, urls: tuple[str | None, ...]) -> str:
    """Checks before any work. `service=True` also requires the named environment file."""
    if service:
        service_env_file()
    mode = check_mode(settings, *urls, service=service)
    for url in dict.fromkeys(url for url in urls if url):
        revision = check_database(url)
        log.info("preflight ok", extra={"mode": mode, "database": make_url(url).database, "revision": revision})
    return mode


def is_service() -> bool:
    return os.environ.get("BTIS_SERVICE") == "1"


def main_entry(process: str, main: Callable[[list[str] | None], int]) -> None:
    raise SystemExit(run_service(process, main, sys.argv[1:]))
