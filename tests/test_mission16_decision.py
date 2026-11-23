"""Controlled paper trading fails while a critical row is missing or not a pass. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.certification import (
    DECISION_VERSION,
    certify_chain,
    certify_experiment,
    certify_freshness,
    certify_latency,
    certify_math,
    certify_recovery,
    certify_security,
    certify_trace,
    decide,
    register,
)
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models.btps import PaperAccount

WHEN = datetime(2026, 11, 23, 12, 17, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def _session(url: str):
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    return create_engine(url, poolclass=NullPool)


def test_an_unevaluated_critical_row_fails_the_decision() -> None:
    engine = _session(_url())
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection)
                with pytest.raises(ConfigError, match="registry"):
                    decide(session, "research-operator", WHEN)
                register(session, "research-operator", WHEN)
                row = decide(session, "research-operator", WHEN)
                again = decide(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.state == "FAIL" and row.rule_version == DECISION_VERSION
                assert "chain_continuity NOT_EVALUATED" in row.evidence
                assert row.evidence.endswith("live execution is not authorized")
                assert row.execution_enabled is False
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_the_stored_blockers_fail_controlled_paper_trading() -> None:
    engine = _session(_url())
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection)
                register(session, "research-operator", WHEN)
                certify_chain(session, "research-operator", WHEN)
                certify_math(session, "research-operator", WHEN)
                certify_trace(session, "research-operator", WHEN)
                certify_recovery(session, "research-operator", WHEN)
                certify_freshness(session, "research-operator", WHEN)
                certify_security(session, "research-operator", WHEN)
                certify_latency(session, "research-operator", WHEN)
                certify_experiment(session, "research-operator", WHEN)
                row = decide(session, "research-operator", WHEN)
                assert row.state == "FAIL"
                assert "chain_continuity FAIL" in row.evidence
                assert "governance_gate FAIL" in row.evidence
                assert "paper_experiment FAIL" in row.evidence
                assert "recovery CONDITIONAL" in row.evidence
                assert "fee_identity" not in row.evidence
                assert "signing_isolation" not in row.evidence
                assert row.evidence.endswith("live execution is not authorized")
                assert session.scalar(select(func.count()).select_from(PaperAccount)) == 0
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.certification_results")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btps.paper_accounts")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0037_certification_requirements"
    finally:
        engine.dispose()
