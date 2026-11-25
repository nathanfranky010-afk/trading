"""The closure decision stays REJECTED. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.api.app import create_app
from app.backtesting.certification import PACKAGES
from app.backtesting.project_closure import DECISION_VERSION, closure_decision, record_closure_decision
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 19, 53, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_closure_decision_rejects_blockers_and_defers_without_them() -> None:
    assert closure_decision(5301, False, 0) == "REJECTED"
    assert closure_decision(0, True, 0) == "REJECTED"
    assert closure_decision(0, False, 1) == "REJECTED"
    assert closure_decision(5301, True, 5) == "REJECTED"
    assert closure_decision(0, True, 1) == "DEFERRED"


def test_project_closure_rejects_the_current_candidate() -> None:
    url = _url()
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection)
                with pytest.raises(ConfigError, match="operator"):
                    record_closure_decision(session, "  ", WHEN)
                row = record_closure_decision(session, "research-operator", WHEN)
                again = record_closure_decision(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == DECISION_VERSION and row.state == "REJECTED"
                assert row.scope == "research database" and row.closes_project is False
                assert row.certified is False and row.authorizes_live is False and row.reviewer_count == 0
                assert "rejects project closure" in row.evidence and "does not authorize live trading" in row.evidence
                assert "CERTIFIED" not in row.evidence and "://" not in row.evidence
                assert row.execution_enabled is False and row.result_is_performance is False
                assert connection.execute(text("SELECT count(*) FROM btbs.platform_decisions")).scalar_one() == 0
                client = TestClient(create_app(lambda: session, auth=None, close_sessions=False))
                stored = client.get("/btbs")
                start = stored.text.index("<h2>Project closure</h2>")
                section = stored.text[start:stored.text.index("</section>", start)]
                assert ">REJECTED<" in section
                for word in (">ACCEPTED<", ">CERTIFIED<", ">HEALTHY<", ">CLOSED<"):
                    assert word not in section
                assert "No stored release candidate." in stored.text
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert PACKAGES == ("blockchain", "paper", "risk", "execution")
            for table in (
                "closure_reconciliation",
                "closure_architecture",
                "closure_research",
                "closure_risk",
                "closure_governance",
                "closure_security",
                "closure_reliability",
                "closure_release",
                "closure_runbooks",
                "closure_ownership",
                "closure_residual",
                "closure_rehearsal",
                "closure_decisions",
                "platform_decisions",
                "platform_requirements",
            ):
                assert connection.execute(text(f"SELECT count(*) FROM btbs.{table}")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btps.paper_accounts")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btrs.risk_policies")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btrs.risk_decisions")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.research_approvals")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.agent_contracts")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btes.execution_orders")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.reliability_runbooks")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.recovery_backups")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btis.operational_incidents")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btss.strategies WHERE status = 'VALIDATED'")).scalar_one() == 0
            assert connection.execute(text("SELECT to_regclass('btbs.governance_versions')")).scalar_one() is None
            assert "ResearchApproval" not in (project_root() / "app" / "paper" / "account.py").read_text(encoding="utf-8")
            job = connection.execute(text("SELECT cursor, status FROM btis.collection_jobs WHERE id = 109")).one()
            assert job.cursor == "9544050" and job.status == "paused"
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0337_runtime_decoder_status"
    finally:
        engine.dispose()
