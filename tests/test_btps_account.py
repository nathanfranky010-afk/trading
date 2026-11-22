"""A paper account replays its journal. Rows stay on btis_test and roll back."""

import os
from datetime import datetime, timezone
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models import SubnetLifecycle
from app.database.models.btps import PaperAccount, PaperEntry, PaperLeg
from app.paper.account import deposit, open_account, post_buy, post_sell, snapshot, withdraw

WHEN = datetime(2026, 11, 22, 16, 30, tzinfo=timezone.utc)
TAO = 1_000_000_000


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_journal_reconciles_and_cannot_execute() -> None:
    source = Path("app/paper/account.py").read_text()
    assert "bittensor" not in source
    assert "submit_" not in source
    url = _url()
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            session = Session(bind=connection)
            opened = open_account(session, "probe", 100 * TAO, WHEN)
            assert opened.tao_rao == 100 * TAO
            assert opened.available_rao == 100 * TAO
            assert opened.reserved_rao == 0
            assert opened.execution_enabled is False
            assert open_account(session, "probe", 100 * TAO, WHEN).account_id == opened.account_id
            assert session.scalar(select(func.count()).select_from(PaperEntry).where(PaperEntry.account_id == opened.account_id)) == 1
            with pytest.raises(ConfigError):
                open_account(session, "probe", 90 * TAO, WHEN)
            lifecycle_id = session.scalar(select(SubnetLifecycle.id).order_by(SubnetLifecycle.id).limit(1))
            assert lifecycle_id is not None
            with pytest.raises(ConfigError, match="insufficient_tao"):
                withdraw(session, opened.account_id, "too-much", 101 * TAO)
            assert snapshot(session, opened.account_id).tao_rao == 100 * TAO
            bought = post_buy(session, opened.account_id, "buy-1", lifecycle_id, 10 * TAO, 1_000)
            assert bought.tao_rao == 90 * TAO
            assert bought.alpha_rao == {lifecycle_id: 1_000}
            assert snapshot(session, opened.account_id, {lifecycle_id: None}).equity_tao_rao is None
            assert snapshot(session, opened.account_id, {lifecycle_id: 2 * TAO}).equity_tao_rao == 90 * TAO + (1_000 * 2 * TAO) // TAO
            assert post_buy(session, opened.account_id, "buy-1", lifecycle_id, 10 * TAO, 1_000).tao_rao == 90 * TAO
            with pytest.raises(ConfigError, match="duplicate_ref"):
                post_buy(session, opened.account_id, "buy-1", lifecycle_id, 9 * TAO, 1_000)
            with pytest.raises(ConfigError, match="insufficient_tao"):
                post_buy(session, opened.account_id, "buy-2", lifecycle_id, 91 * TAO, 1)
            sold = post_sell(session, opened.account_id, "sell-1", lifecycle_id, 1_000, 9 * TAO)
            assert sold.tao_rao == 99 * TAO
            assert sold.alpha_rao == {}
            assert sold.realized_tao_rao == -1 * TAO
            marked = snapshot(session, opened.account_id, {lifecycle_id: None})
            assert marked.equity_tao_rao == 99 * TAO
            replay = Session(bind=connection)
            assert snapshot(replay, opened.account_id).tao_rao == 99 * TAO
            assert session.scalar(select(func.count()).select_from(PaperLeg).where(PaperLeg.account_id == opened.account_id)) == 5
            with pytest.raises(IntegrityError):
                with session.begin_nested():
                    session.add(
                        PaperAccount(
                            name="forced",
                            opened_at=WHEN,
                            initial_tao_rao=1,
                            statement="Simulated paper account. Not a blockchain transaction.",
                            execution_enabled=True,
                        )
                    )
                    session.flush()
            added = deposit(session, opened.account_id, "extra", TAO)
            assert added.tao_rao == 100 * TAO
            transaction.rollback()
    finally:
        engine.dispose()
