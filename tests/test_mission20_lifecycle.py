"""The model lifecycle stays unregistered. No model is retrained. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.regime_intelligence import LIFECYCLE_VERSION, record_lifecycle
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models.btss import StrategyVersion

WHEN = datetime(2026, 11, 23, 13, 48, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_lifecycle_is_not_registered() -> None:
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
                hashes = tuple(session.scalars(select(StrategyVersion.code_hash)))
                assert hashes and all(code_hash == "0" for code_hash in hashes)
                with pytest.raises(ConfigError, match="operator"):
                    record_lifecycle(session, "  ", WHEN)
                row = record_lifecycle(session, "research-operator", WHEN)
                again = record_lifecycle(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == LIFECYCLE_VERSION
                assert row.state == "not_registered"
                assert row.version_rows == len(hashes) and row.code_hash_status == "unverifiable"
                assert row.retrained is False and row.replacement_activated is False
                assert "no model was retrained" in row.evidence
                assert tuple(session.scalars(select(StrategyVersion.code_hash))) == hashes
                assert row.execution_enabled is False and row.result_is_performance is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.regime_model_lifecycles")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0104_paper_release_securities"
    finally:
        engine.dispose()
