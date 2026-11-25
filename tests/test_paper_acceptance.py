"""Review, arming, and the blocked operational report. The rows roll back."""

import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models.btss import Strategy, StrategyRun, StrategySignal, StrategyVersion
from app.paper.acceptance import operational_status
from app.paper.account import account_state, open_account
from app.paper.orchestrate import run_account
from app.paper.worker import arm
from app.risk.decision import Policy, evaluate
from app.strategy.validation import (
    approve_strategy,
    reject_signal,
    request_review,
    revoke_signal,
    revoke_strategy,
    validate_signal,
)
from tests.test_btrs_decision import _request

WHEN = datetime(2026, 11, 25, 18, 0, tzinfo=timezone.utc)
TAO = 1_000_000_000


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_unknown_runtime_refuses_and_a_registered_profile_does_not() -> None:
    policy = Policy(risk_budget=Decimal("0.01"), stop_distance=Decimal("0.05"))
    assert evaluate(policy, _request(spec_version=496)).reason == "unsupported_spec"
    assert evaluate(policy, _request(spec_version=494)).verdict == "APPROVE"
    assert evaluate(policy, _request(spec_version=494)).execution_enabled is False


def test_review_arming_and_the_live_report_stay_blocked() -> None:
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
            status, reasons = operational_status(session)
            assert status == "BLOCKED"
            assert "no_ingestion" in reasons and "unarmed" in reasons
            version, signal = _signal(session)
            strategy = session.get(Strategy, version.strategy_id)
            with pytest.raises(ConfigError, match="evidence"):
                approve_strategy(session, version.id, "research-operator", "  ", WHEN)
            approve_strategy(session, version.id, "research-operator", "fixture coverage", WHEN)
            assert strategy is not None and strategy.validation_status == "UNVALIDATED"
            request_review(session, signal.signal_id, "research-operator", WHEN)
            assert signal.validation_status == "VALIDATION_PENDING"
            reject_signal(session, signal.signal_id, "research-operator", WHEN)
            assert signal.validation_status == "REJECTED"
            request_review(session, signal.signal_id, "research-operator", WHEN)
            validate_signal(session, signal.signal_id, "research-operator", WHEN + timedelta(minutes=5), WHEN)
            again = validate_signal(session, signal.signal_id, "research-operator", WHEN + timedelta(minutes=5), WHEN)
            assert again.validation_status == "VALIDATED" and again.execution_enabled is False
            revoke_signal(session, signal.signal_id, "research-operator", WHEN)
            assert signal.validation_status == "REVOKED"
            with pytest.raises(ConfigError, match="revoked"):
                request_review(session, signal.signal_id, "research-operator", WHEN)
            revoke_strategy(session, version.id, "research-operator", "fixture coverage", WHEN)
            second = _another(session, version, signal.run_id, signal.lifecycle_id)
            request_review(session, second.signal_id, "research-operator", WHEN)
            with pytest.raises(ConfigError, match="unapproved_strategy"):
                validate_signal(session, second.signal_id, "research-operator", WHEN + timedelta(minutes=5), WHEN)
            account = open_account(session, "acceptance-paper", 100 * TAO, WHEN)
            assert account_state(session, account.account_id) == "CONFIGURED"
            assert run_account(session, account.account_id).reason == "unarmed"
            arm(session, account.account_id, 10 * TAO, None, None, WHEN)
            assert account_state(session, account.account_id) == "ARMED"
            assert account.execution_enabled is False
            transaction.rollback()
    finally:
        engine.dispose()


def _signal(session: Session) -> tuple[StrategyVersion, StrategySignal]:
    strategy = Strategy(id="acceptance_probe", name="probe", status="RESEARCH", validation_status="UNVALIDATED")
    session.add(strategy)
    session.flush()
    version = StrategyVersion(strategy_id=strategy.id, version="0", code_hash="probe", config_hash="probe", created_at=WHEN)
    session.add(version)
    session.flush()
    run = StrategyRun(version_id=version.id, evaluated_at=WHEN, status="completed")
    session.add(run)
    session.flush()
    signal = StrategySignal(
        signal_id="acceptance-buy",
        run_id=run.id,
        version_id=version.id,
        lifecycle_id=_lifecycle(session),
        netuid=9301,
        action="BUY",
        signal_score=None,
        score_is_probability=False,
        as_of_block=9_650_000,
        as_of=WHEN,
        expires_at=None,
        reference_price_rao=None,
        entry_quote_rao=None,
        data_quality="fixture",
        validation_status="UNVALIDATED",
        execution_enabled=False,
        input_version="acceptance-buy",
    )
    session.add(signal)
    session.flush()
    return version, signal


def _another(session: Session, version: StrategyVersion, run_id: int, lifecycle_id: int) -> StrategySignal:
    signal = StrategySignal(
        signal_id="acceptance-sell",
        run_id=run_id,
        version_id=version.id,
        lifecycle_id=lifecycle_id,
        netuid=9301,
        action="SELL",
        signal_score=None,
        score_is_probability=False,
        as_of_block=9_650_000,
        as_of=WHEN,
        expires_at=None,
        reference_price_rao=None,
        entry_quote_rao=None,
        data_quality="fixture",
        validation_status="UNVALIDATED",
        execution_enabled=False,
        input_version="acceptance-sell",
    )
    session.add(signal)
    session.flush()
    return signal


def _lifecycle(session: Session) -> int:
    from app.database.models import SubnetLifecycle

    row = SubnetLifecycle(
        netuid=9301,
        registered_at_block=9_650_000,
        mechanism=1,
        market_kind="alpha_amm",
        first_seen_block=9_650_000,
    )
    session.add(row)
    session.flush()
    return row.id
