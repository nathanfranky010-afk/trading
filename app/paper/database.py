"""Which database a paper account is allowed to use. The production database `btis` is refused."""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.config.loader import paper_database_url, research_database_url
from app.core.errors import ConfigError
from app.paper.worker import require_test_database

STORE_RESEARCH = "research"
STORE_PAPER = "paper"
T = TypeVar("T")


def serialization_failure(exc: DBAPIError) -> bool:
    return (getattr(exc.orig, "sqlstate", None) or getattr(exc.orig, "pgcode", None)) == "40001"


def paper_transaction(engine: Engine, operation: Callable[[Session], T]) -> T:
    """Retry a database-only paper operation in full, including a conflicting COMMIT."""
    for attempt in range(1, 4):
        try:
            with Session(engine) as session, session.begin():
                return operation(session)
        except DBAPIError as exc:
            if attempt == 3 or not serialization_failure(exc):
                raise
    raise AssertionError("unreachable")


def url_for_paper_mode(mode: str) -> str:
    """REALTIME_PAPER reads the live collector database. Other modes stay on the research database."""
    if mode == "REALTIME_PAPER":
        return require_test_database(paper_database_url())
    return require_test_database(research_database_url())


def store_for_mode(mode: str) -> str:
    """Follow new blocks is the paper database. Replay stored blocks is the research database."""
    if mode == "REALTIME_PAPER":
        return STORE_PAPER
    if mode == "HISTORICAL_REPLAY":
        return STORE_RESEARCH
    raise ConfigError("mode")


def database_name(url: str) -> str:
    """The database name only. A user, password, or host is not returned."""
    name = make_url(url).database or ""
    if name == "btis" or not name.endswith("_test"):
        raise ConfigError("paper worker database name must end with _test")
    return name


def guarded_url(loader) -> str | None:
    """None when that URL is unset. A name that does not end in `_test` is refused."""
    try:
        url = loader()
    except ConfigError as exc:
        if str(exc).startswith("set one of"):
            return None
        raise
    return require_test_database(url)


def select_account_url(
    found: list[tuple[str, str, int]],
    research: str | None,
    paper: str | None,
) -> tuple[str, int]:
    """Pick the URL that matches the account mode.

    A REALTIME_PAPER row is used only from the paper URL. A historical row is used from the
    research URL. When only one URL is configured, that URL is both.
    """
    if not found:
        raise ConfigError("paper account was not found")
    live = paper or research
    realtime = [item for item in found if item[1] == "REALTIME_PAPER" and item[0] == live]
    if realtime:
        return realtime[0][0], realtime[0][2]
    if any(item[1] == "REALTIME_PAPER" for item in found):
        raise ConfigError("REALTIME_PAPER accounts are read from BTIS_PAPER_DATABASE_URL or BTIS_DATABASE_URL")
    historical = [item for item in found if item[1] != "REALTIME_PAPER" and (research is None or item[0] == research)]
    if historical:
        return historical[0][0], historical[0][2]
    raise ConfigError("paper account was not found")
