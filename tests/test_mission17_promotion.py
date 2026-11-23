"""Promotion stays refused. No account is opened. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.promotion_request import RULE_VERSION, request_promotion
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models.btps import PaperAccount
from app.database.models.btss import Strategy

WHEN = datetime(2026, 11, 23, 12, 34, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_promotion_stays_refused() -> None:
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
                    request_promotion(session, "  ", WHEN)
                row = request_promotion(session, "research-operator", WHEN)
                again = request_promotion(session, "research-operator", WHEN)
                assert again.id == row.id
                assert row.rule_version == RULE_VERSION
                assert row.state == "refused" and row.governance_present is False
                assert row.paper_accounts == 0 and row.approved_reviews == 0 and row.paper_account_id is None
                assert "btbs.governance_versions is absent" in row.evidence
                assert "reactivate raises approval" in row.evidence
                assert "no account was opened" in row.evidence
                assert row.execution_enabled is False
                assert session.scalar(select(func.count()).select_from(PaperAccount)) == 0
                assert session.scalars(select(Strategy.status)).all() == ["RESEARCH"] * 12
                assert session.scalar(select(func.count()).select_from(Strategy).where(Strategy.status == "VALIDATED")) == 0
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.promotion_requests")).scalar_one() == 0
            assert connection.execute(text("SELECT to_regclass('btbs.governance_versions')")).scalar_one() is None
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0057_portfolio_policy_requests"
    finally:
        engine.dispose()
