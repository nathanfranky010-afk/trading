"""Research, paper, risk, and dry-run code stay off the signing path and off the production URL."""

from pathlib import Path

import pytest

from app.config.loader import RESEARCH_URL_NAMES, research_database_url
from app.core.errors import ConfigError
from app.core.submission_scan import chain_execute, names_swap_quote

PACKAGES = ("blockchain", "paper", "risk", "execution")
BANNED = (
    "submit_shielded",
    "submit_call",
    "submit_signature",
    "submit_signed",
    "sign_and_submit",
    "author_submit",
    "Keypair",
    "prepare_call",
    "bittensor.intents",
    ".execute(",
    "execution_enabled=True",
    "execution_enabled = True",
)


def test_the_four_packages_do_not_sign_or_submit() -> None:
    offenders: list[str] = []
    for package in PACKAGES:
        for path in Path("app", package).rglob("*.py"):
            for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
                code = line.split("#", 1)[0]
                stripped = code.strip()
                if stripped.startswith("import bittensor") or stripped.startswith("from bittensor"):
                    if path.name != "sdk.py" or package != "blockchain":
                        offenders.append(f"{path}:{line_number} imports bittensor")
                if names_swap_quote(code, path.name):
                    offenders.append(f"{path}:{line_number} names sim_swap")
                for token in BANNED:
                    present = chain_execute(code) if token == ".execute(" else token in code
                    if present:
                        offenders.append(f"{path}:{line_number} contains {token}")
    assert offenders == []


def test_research_pages_ignore_the_worker_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    assert RESEARCH_URL_NAMES == ("BTIS_RESEARCH_DATABASE_URL", "BTIS_TEST_DATABASE_URL")
    research = Path("app/api/research.py").read_text(encoding="utf-8")
    assert "research_database_url()" in research
    assert "settings.database_url" not in research
    production = "postgresql+psycopg://reader@127.0.0.1/btis"
    research_url = "postgresql+psycopg://reader@127.0.0.1/btis_test"

    def production_only(name: str, **_kwargs: object) -> str | None:
        return production if name == "BTIS_DATABASE_URL" else None

    monkeypatch.setattr("app.config.loader.environment_value", production_only)
    with pytest.raises(ConfigError, match="research pages"):
        research_database_url()

    def both(name: str, **_kwargs: object) -> str | None:
        if name == "BTIS_DATABASE_URL":
            return production
        if name == "BTIS_TEST_DATABASE_URL":
            return research_url
        return None

    monkeypatch.setattr("app.config.loader.environment_value", both)
    assert research_database_url() == research_url
