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
from app.database.models import Block, LiquidityEstimate, SubnetLifecycle
from app.database.models.btps import PaperAttempt, PaperEntry, PaperOrder
from app.database.partitions import ensure_block_span
from app.database.models.btss import Strategy, StrategyCheckpoint, StrategyRun, StrategySignal, StrategyVersion
from app.paper.account import open_account, post_buy, post_sell
from app.paper.follow import note_skipped_held_exits
from app.paper.policy import PaperRiskLimits, stored_policy
from app.paper.policy_validate import opening_version_id, set_auto_validation, validate_held_exits
from app.paper.recheck import recheck_unvalidated
from app.paper.signal import propose
from app.paper.worker import _pending, arm, run_once
from app.risk.decision import Policy, evaluate
from app.strategy.registry import CONSUMER
from app.strategy.validation import approve_strategy, revoke_strategy
from tests.test_strategy_follow import _request

WHEN = datetime(2026, 12, 8, 15, tzinfo=timezone.utc)
TAO = 1_000_000_000
SELL = 1_000
MISSING = Path("/tmp/btis-no-such-env-file")
BLOCK = 9_900_010
MARK = 9_910_200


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
            _signal(session, other_version, held, "sell-held", "SELL", WHEN + timedelta(minutes=3))
            _signal(session, opener, other, "sell-flat", "SELL", WHEN + timedelta(minutes=4))
            _signal(session, revoked, revoked_life, "sell-revoked", "SELL", WHEN + timedelta(minutes=5))
            _signal(session, opener, held, "reduce-held", "REDUCE", WHEN + timedelta(minutes=6))
            stored = validate_held_exits(
                session,
                account.account_id,
                WHEN + timedelta(hours=1),
                watermark=20,
                max_lag_blocks=150,
                limit=10,
            )
            assert stored == 1
            assert session.get(StrategySignal, "sell-held").validation_status == "VALIDATED"
            assert session.get(StrategySignal, "reduce-held").validation_status == "EXPIRED"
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


def test_one_lifecycle_fills_only_its_newest_in_window_exit() -> None:
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            session = Session(bind=connection)
            lifecycle = _lifecycle(session, 96031)
            version = _version(session, "one-exit")
            approve_strategy(session, version.id, "Nathan", "opens and exits", WHEN)
            account = open_account(session, "one-exit", 100 * TAO, WHEN)
            arm(session, account.account_id, SELL, None, None, WHEN)
            set_auto_validation(session, account.account_id, True, 24, 10, WHEN)
            _open(session, account.account_id, version, lifecycle, "open-one", alpha=5_000)
            _signal(session, version, lifecycle, "sell-old", "SELL", WHEN + timedelta(minutes=2), block=MARK - 1, price=5_000_000)
            _signal(session, version, lifecycle, "sell-new", "SELL", WHEN + timedelta(minutes=4), block=MARK, price=5_000_000)
            _signal(session, version, lifecycle, "sell-stale", "SELL", WHEN - timedelta(minutes=5), block=MARK, price=5_000_000)
            _signal(session, version, lifecycle, "sell-far", "SELL", WHEN + timedelta(minutes=6), block=MARK - 400, price=5_000_000)
            _book_exit(connection, session, lifecycle, MARK)
            session.add(StrategyCheckpoint(consumer=CONSUMER, watermark_block=MARK, updated_at=WHEN))
            session.flush()
            moment = WHEN + timedelta(hours=1)
            stored = validate_held_exits(
                session, account.account_id, moment, watermark=MARK, max_lag_blocks=150, limit=10
            )
            assert stored == 1
            assert session.get(StrategySignal, "sell-new").validation_status == "VALIDATED"
            assert session.get(StrategySignal, "sell-old").validation_status == "EXPIRED"
            assert session.get(StrategySignal, "sell-stale").validation_status == "UNVALIDATED"
            assert session.get(StrategySignal, "sell-far").validation_status == "UNVALIDATED"
            worker = arm(session, account.account_id, SELL, None, None, WHEN)
            policy = stored_policy(worker, PaperRiskLimits(8, False, "btrs-paper-policy-v1"))
            filled = propose(session, policy, account.account_id, "sell-new", moment, SELL, None)
            skipped = propose(session, policy, account.account_id, "sell-old", moment, SELL, None)
            assert filled.reason == "approved"
            assert skipped.reason == "expired"
            assert _filled_exit_ids(session, account.account_id) == ["sell-new"]
            post_sell(session, account.account_id, "flatten-one", lifecycle, 4_000, TAO)
            closed = _signal(session, version, lifecycle, "sell-closed", "SELL", WHEN + timedelta(minutes=8), block=MARK, price=5_000_000)
            closed.validation_status = "VALIDATED"
            closed.expires_at = moment + timedelta(hours=1)
            session.flush()
            after = propose(session, policy, account.account_id, "sell-closed", moment, SELL, None)
            assert after.reason == "position_closed"
            assert _filled_exit_ids(session, account.account_id) == ["sell-new"]
            transaction.rollback()
    finally:
        engine.dispose()


def test_a_reopened_position_uses_the_later_buy_and_fills() -> None:
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            session = Session(bind=connection)
            lifecycle = _lifecycle(session, 96041)
            first = _version(session, "open-first")
            second = _version(session, "open-second")
            approve_strategy(session, first.id, "Nathan", "first open", WHEN)
            approve_strategy(session, second.id, "Nathan", "reopen", WHEN)
            revoke_strategy(session, first.id, "Nathan", "closed already", WHEN + timedelta(minutes=1))
            account = open_account(session, "reopen", 100 * TAO, WHEN)
            arm(session, account.account_id, SELL, None, None, WHEN)
            set_auto_validation(session, account.account_id, True, 24, 10, WHEN)
            _open(session, account.account_id, first, lifecycle, "open-a", alpha=5_000)
            post_sell(session, account.account_id, "close-a", lifecycle, 5_000, TAO)
            _open(session, account.account_id, second, lifecycle, "open-b", alpha=5_000)
            assert opening_version_id(session, account.account_id, lifecycle) == second.id
            _signal(session, first, lifecycle, "sell-reopen", "SELL", WHEN + timedelta(minutes=9), block=MARK, price=5_000_000)
            _book_exit(connection, session, lifecycle, MARK)
            session.add(StrategyCheckpoint(consumer=CONSUMER, watermark_block=MARK, updated_at=WHEN))
            session.flush()
            moment = WHEN + timedelta(hours=1)
            assert validate_held_exits(
                session, account.account_id, moment, watermark=MARK, max_lag_blocks=150, limit=10
            ) == 1
            worker = arm(session, account.account_id, SELL, None, None, WHEN)
            proposal = propose(
                session,
                stored_policy(worker, PaperRiskLimits(8, False, "btrs-paper-policy-v1")),
                account.account_id,
                "sell-reopen",
                moment,
                SELL,
                None,
            )
            assert proposal.reason == "approved"
            assert _filled_exit_ids(session, account.account_id) == ["sell-reopen"]
            transaction.rollback()
    finally:
        engine.dispose()


def test_skip_ahead_records_an_attempt_for_a_passed_exit() -> None:
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            session = Session(bind=connection)
            lifecycle = _lifecycle(session, 96051)
            version = _version(session, "skip-exit")
            approve_strategy(session, version.id, "Nathan", "still open", WHEN)
            account = open_account(session, "skip-exit", 100 * TAO, WHEN)
            arm(session, account.account_id, SELL, None, None, WHEN)
            _open(session, account.account_id, version, lifecycle, "open-skip", alpha=5_000)
            _signal(session, version, lifecycle, "sell-passed", "SELL", WHEN + timedelta(minutes=2), block=MARK - 2)
            session.add(StrategyCheckpoint(consumer=CONSUMER, watermark_block=MARK, updated_at=WHEN))
            session.flush()
            noted = note_skipped_held_exits(session, account.account_id, MARK, "", MARK, 150)
            assert noted == 1
            attempt = session.scalar(select(PaperAttempt).where(PaperAttempt.signal_id == "sell-passed"))
            assert attempt is not None and attempt.reason == "unvalidated"
            assert note_skipped_held_exits(session, account.account_id, MARK, "", MARK, 150) == 0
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
    price: int | None = None,
) -> StrategySignal:
    signal = StrategySignal(
            signal_id=signal_id,
            run_id=session.scalar(select(StrategyRun.id).where(StrategyRun.version_id == version.id)),
            version_id=version.id,
            lifecycle_id=lifecycle_id,
            netuid=session.get(SubnetLifecycle, lifecycle_id).netuid,
            action=action,
            score_is_probability=False,
            as_of_block=block,
            as_of=moment,
            reference_price_rao=None if price is None else Decimal(price),
            data_quality="incomplete",
            validation_status="UNVALIDATED",
            execution_enabled=False,
            input_version=signal_id,
        )
    session.add(signal)
    session.flush()
    return signal


def _book_exit(connection, session: Session, lifecycle: int, block: int) -> None:
    ensure_block_span(connection, block - 1, block + 1)
    session.add(
        Block(
            block_number=block,
            block_hash=f"0x{block:064x}",
            parent_hash=f"0x{block - 1:064x}",
            block_time=WHEN,
            spec_version=493,
            extrinsic_count=0,
            event_count=0,
            source="backfill",
        )
    )
    session.add(
        LiquidityEstimate(
            lifecycle_id=lifecycle,
            block_number=block,
            direction="alpha_to_tao",
            size_rao=SELL,
            model_version="paper-v1",
            output_rao=TAO,
            slippage_rao=0,
            stale=False,
        )
    )
    session.flush()


def _filled_exit_ids(session: Session, account_id: int) -> list[str]:
    rows = session.scalars(
        select(PaperOrder.signal_id)
        .where(
            PaperOrder.account_id == account_id,
            PaperOrder.action.in_(("SELL", "REDUCE")),
            PaperOrder.status == "filled",
        )
        .order_by(PaperOrder.id)
    ).all()
    sells = session.scalar(
        select(PaperEntry.id).where(PaperEntry.account_id == account_id, PaperEntry.kind == "sell")
    )
    assert sells is not None
    return list(rows)


def _open(session: Session, account_id: int, version: StrategyVersion, lifecycle_id: int, signal_id: str, alpha: int = 5_000) -> None:
    _signal(session, version, lifecycle_id, signal_id, "BUY", WHEN, block=1)
    session.add(
        PaperOrder(
            account_id=account_id,
            order_key=signal_id,
            decision_id=signal_id,
            signal_id=signal_id,
            status="filled",
            action="BUY",
            reason="approved",
            execution_enabled=False,
        )
    )
    session.flush()
    post_buy(session, account_id, signal_id, lifecycle_id, TAO, alpha)
