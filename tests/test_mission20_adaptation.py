"""Adaptation stays refused. Exposure is not increased. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.regime_intelligence import ADAPTATION_VERSION, record_adaptation
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models.btss import Strategy

WHEN = datetime(2026, 11, 23, 13, 44, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_adaptation_is_refused() -> None:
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
                before = tuple((row.id, row.status) for row in session.scalars(select(Strategy).order_by(Strategy.id)))
                with pytest.raises(ConfigError, match="operator"):
                    record_adaptation(session, "  ", WHEN)
                row = record_adaptation(session, "research-operator", WHEN)
                again = record_adaptation(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == ADAPTATION_VERSION
                assert row.state == "refused" and row.governance_present is False and row.activated is False
                assert row.exposure_increased is False and row.exposure_rao is None
                assert "reactivate raises approval" in row.evidence
                assert "exposure was not increased" in row.evidence
                after = tuple((item.id, item.status) for item in session.scalars(select(Strategy).order_by(Strategy.id)))
                assert after == before and all(status == "RESEARCH" for _, status in after)
                assert row.execution_enabled is False and row.result_is_performance is False
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.regime_adaptations")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0104_paper_release_securities"
    finally:
        engine.dispose()
