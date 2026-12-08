"""Held exits can validate, the paper cap is 8, and non-trades are not fetched."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.config.loader import environment_value, load_config, project_root
from app.database.models import SubnetLifecycle
from app.database.models.btps import PaperAttempt, PaperOrder
from app.database.models.btss import Strategy, StrategyCheckpoint, StrategyRun, StrategySignal, StrategyVersion
from app.paper.account import open_account, post_buy
from app.paper.policy import PaperRiskLimits, stored_policy
from app.paper.policy_validate import set_auto_validation, validate_held_exits
from app.paper.recheck import recheck_unvalidated
from app.paper.signal import propose
from app.paper.worker import _pending, arm, run_once
from app.risk.decision import Policy, evaluate
from app.strategy.registry import CONSUMER
from app.strategy.validation import approve_strategy, revoke_strategy
from tests.test_strategy_follow import _request

WHEN = datetime(2026, 12, 8, 15, tzinfo=timezone.utc)
TAO = 1_000_000_000
MISSING = Path("/tmp/btis-no-such-env-file")
BLOCK = 9_900_010


def test_the_paper_cap_in_config_is_8_and_an_exit_is_not_position_limit() -> None:
    settings = load_config(project_root() / "config" / "base.yaml", require_database=False, environ={}, env_file=MISSING)
    assert settings.paper.risk.max_open_positions == 8
    policy = Policy(
        risk_budget=Decimal("0.01"),
        stop_distance=Decimal("0.05"),
        max_open_positions=8,
        allow_scale_in=False,
        require_quote=False,
        require_regime=False,
        require_correlation=False,
        require_volatility=False,
        require_drawdown=False,
        require_expiry=False,
        version="btrs-paper-policy-v1",
    )
    decision = evaluate(
        policy,
        _request(
            action="SELL",
            held_alpha_rao=TAO,
            requested_rao=100,
            open_positions=8,
            lifecycle_already_open=True,
        ),
    )
    assert decision.reason != "position_limit"
    assert decision.verdict == "APPROVE"
    assert decision.execution_enabled is False


def test_a_held_exit_is_validated_and_an_unheld_or_revoked_exit_is_not(monkeypatch) -> None:
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            session = Session(bind=connection)
            held = _lifecycle(session, 96011)
            other = _lifecycle(session, 96012)
            revoked_life = _lifecycle(session, 96013)
            opener = _version(session, "exit-opener")
            other_version = _version(session, "exit-other")
            revoked = _version(session, "buy_and_hold")
            approve_strategy(session, opener.id, "Nathan", "opened the position", WHEN)
            approve_strategy(session, revoked.id, "Nathan", "opened then revoked", WHEN)
            revoke_strategy(session, revoked.id, "Nathan", "revoked", WHEN + timedelta(minutes=1))
            account = open_account(session, "exit-held", 100 * TAO, WHEN)
            arm(session, account.account_id, TAO, None, None, WHEN)
            set_auto_validation(session, account.account_id, True, 24, 10, WHEN)
            _open(session, account.account_id, opener, held, "open-held")
            _open(session, account.account_id, revoked, revoked_life, "open-revoked")
            post_buy(session, account.account_id, "fill-held", held, TAO, 1_000)
            post_buy(session, account.account_id, "fill-revoked", revoked_life, TAO, 1_000)
            _signal(session, other_version, held, "sell-held", "SELL", WHEN + timedelta(minutes=3))
            _signal(session, opener, other, "sell-flat", "SELL", WHEN + timedelta(minutes=4))
            _signal(session, revoked, revoked_life, "sell-revoked", "SELL", WHEN + timedelta(minutes=5))
            _signal(session, opener, held, "reduce-held", "REDUCE", WHEN + timedelta(minutes=6))
            stored = validate_held_exits(session, account.account_id, WHEN + timedelta(hours=1), limit=10)
            assert stored == 2
            assert session.get(StrategySignal, "sell-held").validation_status == "VALIDATED"
            assert session.get(StrategySignal, "reduce-held").validation_status == "VALIDATED"
            assert session.get(StrategySignal, "sell-flat").validation_status == "UNVALIDATED"
            assert session.get(StrategySignal, "sell-revoked").validation_status == "UNVALIDATED"
            assert all(row.execution_enabled is False for row in session.scalars(select(StrategySignal)))
            session.add(StrategyCheckpoint(consumer=CONSUMER, watermark_block=20, updated_at=WHEN))
            session.add(
                PaperAttempt(
                    account_id=account.account_id,
                    signal_id="sell-late",
                    block_number=7,
                    reason="unvalidated",
                )
            )
            _signal(session, other_version, held, "sell-late", "SELL", WHEN + timedelta(minutes=7), block=7)
            session.flush()
            monkeypatch.setattr("app.paper.signal.signal_outside_universe", lambda *_args, **_kwargs: True)
            worker = arm(session, account.account_id, TAO, None, None, WHEN)
            updated = recheck_unvalidated(
                session,
                account.account_id,
                stored_policy(worker, PaperRiskLimits(8, False, "btrs-paper-policy-v1")),
                TAO,
                watermark=20,
                max_lag_blocks=150,
                returns_for=lambda _session, _signal, _cache: (lambda: None),
            )
            late = session.get(StrategySignal, "sell-late")
            attempt = session.scalar(select(PaperAttempt).where(PaperAttempt.signal_id == "sell-late"))
            assert late.validation_status == "VALIDATED"
            assert late.execution_enabled is False
            assert attempt.reason != "unvalidated"
            assert attempt.reason != "outside_universe"
            assert attempt.reason != "position_limit"
            assert updated == 1
            proposal = propose(
                session,
                stored_policy(worker, PaperRiskLimits(3, False, "btrs-paper-policy-v1")),
                account.account_id,
                "sell-held",
                WHEN + timedelta(hours=1),
                TAO,
                None,
            )
            assert proposal.reason != "outside_universe"
            assert proposal.reason != "position_limit"
            assert proposal.execution_enabled is False
            transaction.rollback()
    finally:
        engine.dispose()


def test_pending_skips_hold_blocked_and_no_signal() -> None:
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            session = Session(bind=connection)
            lifecycle = _lifecycle(session, 96021)
            version = _version(session, "pending-filter")
            account = open_account(session, "pending-filter", 100 * TAO, WHEN)
            worker = arm(session, account.account_id, TAO, None, None, WHEN)
            worker.last_block = BLOCK - 1
            worker.last_signal_id = ""
            session.add(StrategyCheckpoint(consumer=CONSUMER, watermark_block=BLOCK + 1, updated_at=WHEN))
            for signal_id, action in (
                ("a-hold", "HOLD"),
                ("b-buy", "BUY"),
                ("c-none", "NO_SIGNAL"),
                ("d-sell", "SELL"),
                ("e-blocked", "BLOCKED"),
            ):
                _signal(session, version, lifecycle, signal_id, action, WHEN, block=BLOCK)
            session.flush()
            found = [row.signal_id for row in _pending(session, worker, BLOCK + 1, 10)]
            assert found == ["b-buy", "d-sell"]
            only = open_account(session, "pending-skips", 100 * TAO, WHEN)
            skipped = arm(session, only.account_id, TAO, None, None, WHEN)
            skipped.last_block = BLOCK
            skipped.last_signal_id = "e-blocked"
            for signal_id, action in (("z-hold", "HOLD"), ("z-none", "NO_SIGNAL"), ("z-blocked", "BLOCKED")):
                _signal(session, version, lifecycle, signal_id, action, WHEN, block=BLOCK + 1)
            session.flush()
            assert _pending(session, skipped, BLOCK + 1, 10) == []
            assert (skipped.last_block, skipped.last_signal_id) == (BLOCK + 1, "z-none")
            again = run_once(session, only.account_id, limit=10)
            assert again.processed == 0
            assert again.last_signal_id == "z-none"
            transaction.rollback()
    finally:
        engine.dispose()


def _engine():
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    name = str(make_url(url).database or "")
    if name == "btis" or not name.endswith("_test"):
        pytest.fail("database name must end with _test and must not be btis")
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    return create_engine(url, poolclass=NullPool)


def _lifecycle(session: Session, netuid: int) -> int:
    row = SubnetLifecycle(
        netuid=netuid,
        registered_at_block=1,
        mechanism=1,
        market_kind="alpha_amm",
        first_seen_block=1,
    )
    session.add(row)
    session.flush()
    return row.id


def _version(session: Session, name: str) -> StrategyVersion:
    session.add(Strategy(id=name, name=name, status="RESEARCH", validation_status="UNVALIDATED"))
    session.flush()
    version = StrategyVersion(strategy_id=name, version="0", code_hash=name, config_hash=name, created_at=WHEN)
    session.add(version)
    session.flush()
    session.add(StrategyRun(version_id=version.id, evaluated_at=WHEN, status="completed"))
    session.flush()
    return version


def _signal(
    session: Session,
    version: StrategyVersion,
    lifecycle_id: int,
    signal_id: str,
    action: str,
    moment: datetime,
    block: int = 5,
) -> None:
    session.add(
        StrategySignal(
            signal_id=signal_id,
            run_id=session.scalar(select(StrategyRun.id).where(StrategyRun.version_id == version.id)),
            version_id=version.id,
            lifecycle_id=lifecycle_id,
            netuid=session.get(SubnetLifecycle, lifecycle_id).netuid,
            action=action,
            score_is_probability=False,
            as_of_block=block,
            as_of=moment,
            data_quality="incomplete",
            validation_status="UNVALIDATED",
            execution_enabled=False,
            input_version=signal_id,
        )
    )
    session.flush()


def _open(session: Session, account_id: int, version: StrategyVersion, lifecycle_id: int, signal_id: str) -> None:
    _signal(session, version, lifecycle_id, signal_id, "BUY", WHEN, block=1)
    session.add(
        PaperOrder(
            account_id=account_id,
            order_key=signal_id,
            signal_id=signal_id,
            status="filled",
            action="BUY",
            reason="approved",
            execution_enabled=False,
        )
    )
    session.flush()
