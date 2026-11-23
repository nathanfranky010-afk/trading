"""A stored buy is rejected for a missing expiry. No paper account is opened. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.certification import TRACE_VERSION, certify_trace, register
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models.btes import ExecutionOrder
from app.database.models.btps import PaperAccount
from app.database.models.btrs import RiskDecision

WHEN = datetime(2026, 11, 23, 11, 58, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_stored_buy_stops_at_the_missing_expiry() -> None:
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
                with pytest.raises(ConfigError, match="registry"):
                    certify_trace(session, "research-operator", WHEN)
                register(session, "research-operator", WHEN)
                decisions = session.scalar(select(func.count()).select_from(RiskDecision))
                trace, governance = certify_trace(session, "research-operator", WHEN)
                again, governance_again = certify_trace(session, "research-operator", WHEN)
                assert again.id == trace.id and governance_again.id == governance.id
                assert trace.state == "FAIL" and trace.rule_version == TRACE_VERSION
                assert "btrs missing_expiry" in trace.evidence
                assert "permitted empty" in trace.evidence
                assert trace.execution_enabled is False
                assert governance.state == "FAIL"
                assert governance.evidence == "btbs.governance_versions is absent; no paper account was opened"
                assert session.scalar(select(func.count()).select_from(PaperAccount)) == 0
                assert session.scalar(select(func.count()).select_from(ExecutionOrder)) == 0
                assert session.scalar(select(func.count()).select_from(RiskDecision)) == decisions + 1
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.certification_results")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btrs.risk_decisions")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btps.paper_accounts")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0037_certification_requirements"
    finally:
        engine.dispose()
