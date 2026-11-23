"""No paper observation is opened. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.certification import EXPERIMENT_VERSION, certify_experiment, register
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models import Block
from app.database.models.btps import PaperAccount

WHEN = datetime(2026, 11, 23, 12, 12, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_paper_experiment_stays_unopened() -> None:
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
                    certify_experiment(session, "research-operator", WHEN)
                register(session, "research-operator", WHEN)
                numbers = list(session.scalars(select(Block.block_number).order_by(Block.block_number)))
                missing = sum(right - left - 1 for left, right in zip(numbers, numbers[1:]) if right != left + 1)
                row = certify_experiment(session, "research-operator", WHEN)
                again = certify_experiment(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.state == "FAIL" and row.rule_version == EXPERIMENT_VERSION
                assert row.evidence == f"not_opened; paper accounts 0; approved reviews 0; gap of {missing} blocks"
                assert row.evidence.startswith("not_opened")
                assert row.execution_enabled is False
                assert session.scalar(select(func.count()).select_from(PaperAccount)) == 0
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btps.paper_accounts")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.certification_results")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0037_certification_requirements"
    finally:
        engine.dispose()
