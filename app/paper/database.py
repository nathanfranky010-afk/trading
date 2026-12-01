"""Which database a paper account is allowed to use. The production database `btis` is refused."""

from __future__ import annotations

from app.config.loader import paper_database_url, research_database_url
from app.core.errors import ConfigError
from app.paper.worker import require_test_database


def url_for_paper_mode(mode: str) -> str:
    """REALTIME_PAPER reads the live collector database. Other modes stay on the research database."""
    if mode == "REALTIME_PAPER":
        return require_test_database(paper_database_url())
    return require_test_database(research_database_url())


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
