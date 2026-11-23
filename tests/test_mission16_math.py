"""Stored quote fees match the fee identity. The empty journal stays empty. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.certification import MATH_VERSION, certify_math, register
from app.blockchain.parse import FEE_RATE_DENOMINATOR
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models import LiquidityEstimate, SubnetPoolSnapshot
from app.database.models.btbs import BacktestRun

WHEN = datetime(2026, 11, 23, 11, 55, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_fee_identity_matches_and_the_empty_ledger_stays_empty() -> None:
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
                    certify_math(session, "research-operator", WHEN)
                register(session, "research-operator", WHEN)
                quotes = list(session.scalars(select(LiquidityEstimate)))
                assert len(quotes) == 6
                for quote in quotes:
                    rate = session.scalar(
                        select(SubnetPoolSnapshot.fee_rate).where(
                            SubnetPoolSnapshot.block_number == quote.block_number,
                            SubnetPoolSnapshot.lifecycle_id == quote.lifecycle_id,
                        )
                    )
                    assert rate is not None and quote.fee_rao is not None
                    assert int(quote.fee_rao) == (int(quote.size_rao) * int(rate)) // FEE_RATE_DENOMINATOR
                fee, ledger = certify_math(session, "research-operator", WHEN)
                again, ledger_again = certify_math(session, "research-operator", WHEN)
                assert again.id == fee.id and ledger_again.id == ledger.id
                assert fee.state == "PASS" and fee.rule_version == MATH_VERSION
                assert fee.evidence == "checked 6; matched 6; unevaluated 0"
                assert fee.execution_enabled is False
                assert ledger.state == "PASS"
                assert "journal 0" in ledger.evidence and "Sharpe empty" in ledger.evidence
                assert "closed trades 0" in ledger.evidence
                assert "19248739" not in fee.evidence and "19248739" not in ledger.evidence
                assert "price_impact" not in fee.evidence
                stored_loss = session.scalar(select(BacktestRun.net_pnl_rao).where(BacktestRun.id == 82))
                assert stored_loss == -19_248_739
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.certification_results")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0037_certification_requirements"
    finally:
        engine.dispose()
