"""Missions 21, 24, and 25 no longer record. Shared tables stay."""

from __future__ import annotations

from app.api.btbs_page import _agents, _orchestration, _quality
from app.backtesting.mission_retirement import EXCLUSIVE_TABLES, SHARED_TABLES
from app.backtesting.research_agents import record_contract
from app.backtesting.research_orchestration import JOB_ID, TEMPLATES, record_campaign
from app.backtesting.research_qa import record_benchmark
from app.config.loader import project_root
from app.core.errors import ConfigError
from app.database.research_guard import assert_migration_database


def test_recorders_insert_nothing() -> None:
    for call in (record_campaign, record_contract, record_benchmark):
        try:
            call(None, "owner", None)
        except ConfigError as exc:
            assert "superseded" in str(exc)
            assert "inserts no row" in str(exc)
        else:
            raise AssertionError(call.__name__)
    assert JOB_ID == 109
    assert TEMPLATES == "hold_tao,buy_and_hold,momentum,mean_reversion"


def test_notice_replaces_the_old_sections() -> None:
    for title, html in (
        ("Research orchestration", _orchestration(None)),
        ("Agents", _agents(None)),
        ("Quality assurance", _quality(None)),
    ):
        assert title in html
        assert "Superseded on 6 December 2026" in html
        assert 'href="/desk"' in html
    assert "No stored research campaign" not in _orchestration(None)
    assert "No stored research agent" not in _agents(None)
    assert "No stored quality assurance" not in _quality(None)


def test_drop_list_keeps_shared_tables_and_job_109() -> None:
    assert "collection_jobs" not in EXCLUSIVE_TABLES
    for name in SHARED_TABLES:
        assert name not in EXCLUSIVE_TABLES
    source = (project_root() / "migrations" / "versions" / "0351_retire_mission_recorders.py").read_text(encoding="utf-8")
    assert "collection_jobs" not in source
    assert "assert_migration_database" in source
    with __import__("pytest").raises(RuntimeError):
        assert_migration_database("btis")


def test_historical_docs_keep_a_superseded_banner() -> None:
    root = project_root()
    files = []
    for folder in ("docs/mission21", "docs/mission24", "docs/mission25"):
        files.extend((root / folder).glob("*.md"))
    files.extend((root / "prompts").glob("Bittensor_Mission_21_*.md"))
    files.extend((root / "prompts").glob("Bittensor_Mission_24_*.md"))
    files.extend((root / "prompts").glob("Bittensor_Mission_25_*.md"))
    assert files
    for path in files:
        text = path.read_text(encoding="utf-8")
        assert text.startswith("Superseded"), path.name
        assert "2026-12-06" in text
        assert "docs/research-agent/SPEC_V2.md" in text
