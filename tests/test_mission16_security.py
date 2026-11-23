"""The signing scan passes. The missing approval gate fails. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.certification import BANNED, PACKAGES, SECURITY_VERSION, certify_security, register, signing_offenders
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from tests.test_mission10_isolation import BANNED as ISOLATION_BANNED
from tests.test_mission10_isolation import PACKAGES as ISOLATION_PACKAGES

WHEN = datetime(2026, 11, 23, 12, 7, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_isolation_passes_and_the_approval_gate_fails() -> None:
    assert PACKAGES == ISOLATION_PACKAGES
    assert BANNED == ISOLATION_BANNED
    assert signing_offenders() == []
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
                    certify_security(session, "research-operator", WHEN)
                register(session, "research-operator", WHEN)
                isolation, governance = certify_security(session, "research-operator", WHEN)
                again, governance_again = certify_security(session, "research-operator", WHEN)
                assert again.id == isolation.id and governance_again.id == governance.id
                assert isolation.state == "PASS" and isolation.rule_version == SECURITY_VERSION
                assert isolation.evidence == "signing scan clear; paper and execution do not import bittensor or submit"
                assert isolation.execution_enabled is False
                assert governance.state == "FAIL"
                assert governance.evidence == (
                    "btbs.governance_versions is absent; open_account does not read an approval; reactivate raises approval"
                )
                assert "://" not in isolation.evidence and "://" not in governance.evidence
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.certification_results")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0037_certification_requirements"
    finally:
        engine.dispose()
