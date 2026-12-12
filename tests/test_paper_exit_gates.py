"""Held exits can validate, the paper cap is 8, and non-trades are not fetched.

Each database test runs in one transaction and rolls it back, including when an
assertion fails. Strategy ids are unique. The shared ``btss_registry`` checkpoint
is updated in that transaction and restored by the rollback. Signal blocks sit
above every stored signal so the worker does not read live rows. Each test records
risk decisions under its own policy version, with every requirement flag on, so a
stored ``btrs-paper-policy-v1`` row is left unchanged.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.analytics.liquidity import MODEL_VERSION
from app.config.loader import environment_value, load_config, project_root
from app.database.models import Block, LiquidityEstimate, SubnetLifecycle
from app.database.models.btps import PaperAttempt, PaperEntry, PaperOrder
from app.database.partitions import ensure_block_span
from app.database.models.btss import Strategy, StrategyCheckpoint, StrategyRun, StrategySignal, StrategyVersion
from app.paper.account import open_account, post_buy, post_sell
from app.paper.follow import note_skipped_held_exits
from app.paper.policy import FLAGS, PaperRiskLimits, stored_policy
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
    tag = _tag()
    sell_held = f"sell-held-{tag}"
    reduce_held = f"reduce-held-{tag}"
    sell_flat = f"sell-flat-{tag}"
    sell_revoked = f"sell-revoked-{tag}"
    sell_late = f"sell-late-{tag}"
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection, join_transaction_mode="create_savepoint")
                held = _lifecycle(session)
                other = _lifecycle(session)
                revoked_life = _lifecycle(session)
                opener = _version(session, f"exit-opener-{tag}")
                other_version = _version(session, f"exit-other-{tag}")
                revoked = _version(session, f"buy-and-hold-{tag}")
                approve_strategy(session, opener.id, "Nathan", "opened the position", WHEN)
                approve_strategy(session, revoked.id, "Nathan", "opened then revoked", WHEN)
                revoke_strategy(session, revoked.id, "Nathan", "revoked", WHEN + timedelta(minutes=1))
                account = open_account(session, f"exit-held-{tag}", 100 * TAO, WHEN)
                arm(session, account.account_id, TAO, None, None, WHEN)
                set_auto_validation(session, account.account_id, True, 24, 10, WHEN)
                _open(session, account.account_id, opener, held, f"open-held-{tag}")
                _open(session, account.account_id, revoked, revoked_life, f"open-revoked-{tag}")
                _signal(session, other_version, held, sell_held, "SELL", WHEN + timedelta(minutes=3), block=301)
                _signal(session, opener, other, sell_flat, "SELL", WHEN + timedelta(minutes=4), block=301)
                _signal(session, revoked, revoked_life, sell_revoked, "SELL", WHEN + timedelta(minutes=5), block=301)
                _signal(session, opener, held, reduce_held, "REDUCE", WHEN + timedelta(minutes=6), block=301)
                stored = validate_held_exits(
                    session,
                    account.account_id,
                    WHEN + timedelta(hours=1),
                    watermark=301,
                    max_lag_blocks=150,
                    limit=10,
                )
                assert stored == 1
                assert session.get(StrategySignal, sell_held).validation_status == "VALIDATED"
                assert session.get(StrategySignal, reduce_held).validation_status == "EXPIRED"
                assert session.get(StrategySignal, sell_flat).validation_status == "UNVALIDATED"
                assert session.get(StrategySignal, sell_revoked).validation_status == "UNVALIDATED"
                owned = (sell_held, reduce_held, sell_flat, sell_revoked, f"open-held-{tag}", f"open-revoked-{tag}")
                assert all(session.get(StrategySignal, signal_id).execution_enabled is False for signal_id in owned)
                _checkpoint(session, 301)
                session.add(
                    PaperAttempt(
                        account_id=account.account_id,
                        signal_id=sell_late,
                        block_number=301,
                        reason="unvalidated",
                    )
                )
                _signal(session, other_version, held, sell_late, "SELL", WHEN + timedelta(minutes=7), block=301)
                session.flush()
                monkeypatch.setattr("app.paper.signal.signal_outside_universe", lambda *_args, **_kwargs: True)
                worker = arm(session, account.account_id, TAO, None, None, WHEN)
                updated = recheck_unvalidated(
                    session,
                    account.account_id,
                    _policy(worker, tag, 8),
                    TAO,
                    watermark=301,
                    max_lag_blocks=150,
                    returns_for=lambda _session, _signal, _cache: (lambda: None),
                )
                late = session.get(StrategySignal, sell_late)
                attempt = session.scalar(
                    select(PaperAttempt).where(
                        PaperAttempt.account_id == account.account_id,
                        PaperAttempt.signal_id == sell_late,
                    )
                )
                assert late.validation_status == "VALIDATED"
                assert late.execution_enabled is False
                assert attempt.reason != "unvalidated"
                assert attempt.reason != "outside_universe"
                assert attempt.reason != "position_limit"
                assert updated == 1
                proposal = propose(
                    session,
                    _policy(worker, tag, 3),
                    account.account_id,
                    sell_held,
                    WHEN + timedelta(hours=1),
                    TAO,
                    None,
                )
                assert proposal.reason != "outside_universe"
                assert proposal.reason != "position_limit"
                assert proposal.execution_enabled is False
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_one_lifecycle_fills_only_its_newest_in_window_exit() -> None:
    tag = _tag()
    sell_old = f"sell-old-{tag}"
    sell_new = f"sell-new-{tag}"
    sell_stale = f"sell-stale-{tag}"
    sell_far = f"sell-far-{tag}"
    sell_closed = f"sell-closed-{tag}"
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection, join_transaction_mode="create_savepoint")
                mark = _free_block(session)
                lifecycle = _lifecycle(session)
                version = _version(session, f"one-exit-{tag}")
                approve_strategy(session, version.id, "Nathan", "opens and exits", WHEN)
                account = open_account(session, f"one-exit-{tag}", 100 * TAO, WHEN)
                arm(session, account.account_id, SELL, None, None, WHEN)
                set_auto_validation(session, account.account_id, True, 24, 10, WHEN)
                _open(session, account.account_id, version, lifecycle, f"open-one-{tag}", alpha=5_000)
                _signal(session, version, lifecycle, sell_old, "SELL", WHEN + timedelta(minutes=2), block=mark - 1, price=5_000_000)
                _signal(session, version, lifecycle, sell_new, "SELL", WHEN + timedelta(minutes=4), block=mark, price=5_000_000)
                _signal(session, version, lifecycle, sell_stale, "SELL", WHEN - timedelta(minutes=5), block=mark, price=5_000_000)
                _signal(session, version, lifecycle, sell_far, "SELL", WHEN + timedelta(minutes=6), block=mark - 400, price=5_000_000)
                _book_exit(connection, session, lifecycle, mark)
                _checkpoint(session, mark)
                moment = WHEN + timedelta(hours=1)
                stored = validate_held_exits(
                    session, account.account_id, moment, watermark=mark, max_lag_blocks=150, limit=10
                )
                assert stored == 1
                assert session.get(StrategySignal, sell_new).validation_status == "VALIDATED"
                assert session.get(StrategySignal, sell_old).validation_status == "EXPIRED"
                assert session.get(StrategySignal, sell_stale).validation_status == "UNVALIDATED"
                assert session.get(StrategySignal, sell_far).validation_status == "UNVALIDATED"
                worker = arm(session, account.account_id, SELL, None, None, WHEN)
                policy = _policy(worker, tag, 8)
                filled = propose(session, policy, account.account_id, sell_new, moment, SELL, None)
                skipped = propose(session, policy, account.account_id, sell_old, moment, SELL, None)
                assert filled.reason == "approved"
                assert skipped.reason == "expired"
                assert _filled_exit_ids(session, account.account_id) == [sell_new]
                closed = _signal(session, version, lifecycle, sell_closed, "SELL", WHEN + timedelta(minutes=8), block=mark, price=5_000_000)
                closed.validation_status = "VALIDATED"
                closed.expires_at = moment + timedelta(hours=1)
                session.flush()
                after = propose(session, policy, account.account_id, sell_closed, moment, SELL, None)
                assert after.reason == "position_closed"
                assert _filled_exit_ids(session, account.account_id) == [sell_new]
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_a_reopened_position_uses_the_later_buy_and_fills() -> None:
    tag = _tag()
    sell_reopen = f"sell-reopen-{tag}"
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection, join_transaction_mode="create_savepoint")
                mark = _free_block(session)
                lifecycle = _lifecycle(session)
                first = _version(session, f"open-first-{tag}")
                second = _version(session, f"open-second-{tag}")
                approve_strategy(session, first.id, "Nathan", "first open", WHEN)
                approve_strategy(session, second.id, "Nathan", "reopen", WHEN)
                revoke_strategy(session, first.id, "Nathan", "closed already", WHEN + timedelta(minutes=1))
                account = open_account(session, f"reopen-{tag}", 100 * TAO, WHEN)
                arm(session, account.account_id, SELL, None, None, WHEN)
                set_auto_validation(session, account.account_id, True, 24, 10, WHEN)
                _open(session, account.account_id, first, lifecycle, f"open-a-{tag}", alpha=5_000)
                post_sell(session, account.account_id, f"close-a-{tag}", lifecycle, 5_000, TAO)
                _open(session, account.account_id, second, lifecycle, f"open-b-{tag}", alpha=5_000)
                assert opening_version_id(session, account.account_id, lifecycle) == second.id
                _signal(session, first, lifecycle, sell_reopen, "SELL", WHEN + timedelta(minutes=9), block=mark, price=5_000_000)
                _book_exit(connection, session, lifecycle, mark)
                _checkpoint(session, mark)
                moment = WHEN + timedelta(hours=1)
                assert validate_held_exits(
                    session, account.account_id, moment, watermark=mark, max_lag_blocks=150, limit=10
                ) == 1
                worker = arm(session, account.account_id, SELL, None, None, WHEN)
                proposal = propose(
                    session,
                    _policy(worker, tag, 8),
                    account.account_id,
                    sell_reopen,
                    moment,
                    SELL,
                    None,
                )
                assert proposal.reason == "approved"
                assert _filled_exit_ids(session, account.account_id) == [sell_reopen]
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_skip_ahead_records_an_attempt_for_a_passed_exit() -> None:
    tag = _tag()
    sell_passed = f"sell-passed-{tag}"
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection, join_transaction_mode="create_savepoint")
                mark = _free_block(session)
                lifecycle = _lifecycle(session)
                version = _version(session, f"skip-exit-{tag}")
                approve_strategy(session, version.id, "Nathan", "still open", WHEN)
                account = open_account(session, f"skip-exit-{tag}", 100 * TAO, WHEN)
                arm(session, account.account_id, SELL, None, None, WHEN)
                _open(session, account.account_id, version, lifecycle, f"open-skip-{tag}", alpha=5_000)
                _signal(session, version, lifecycle, sell_passed, "SELL", WHEN + timedelta(minutes=2), block=mark - 2)
                _checkpoint(session, mark)
                noted = note_skipped_held_exits(session, account.account_id, mark, "", mark, 150)
                assert noted == 1
                attempt = session.scalar(
                    select(PaperAttempt).where(
                        PaperAttempt.account_id == account.account_id,
                        PaperAttempt.signal_id == sell_passed,
                    )
                )
                assert attempt is not None and attempt.reason == "unvalidated"
                assert note_skipped_held_exits(session, account.account_id, mark, "", mark, 150) == 0
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_pending_skips_hold_blocked_and_no_signal() -> None:
    tag = _tag()
    buy = f"b-buy-{tag}"
    sell = f"d-sell-{tag}"
    blocked = f"e-blocked-{tag}"
    last_skip = f"z-none-{tag}"
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection, join_transaction_mode="create_savepoint")
                block = _free_block(session)
                lifecycle = _lifecycle(session)
                version = _version(session, f"pending-filter-{tag}")
                account = open_account(session, f"pending-filter-{tag}", 100 * TAO, WHEN)
                worker = arm(session, account.account_id, TAO, None, None, WHEN)
                worker.last_block = block - 1
                worker.last_signal_id = ""
                _checkpoint(session, block + 1)
                for signal_id, action in (
                    (f"a-hold-{tag}", "HOLD"),
                    (buy, "BUY"),
                    (f"c-none-{tag}", "NO_SIGNAL"),
                    (sell, "SELL"),
                    (blocked, "BLOCKED"),
                ):
                    _signal(session, version, lifecycle, signal_id, action, WHEN, block=block)
                session.flush()
                found = [row.signal_id for row in _pending(session, worker, block + 1, 10)]
                assert found == [buy, sell]
                only = open_account(session, f"pending-skips-{tag}", 100 * TAO, WHEN)
                skipped = arm(session, only.account_id, TAO, None, None, WHEN)
                skipped.last_block = block
                skipped.last_signal_id = blocked
                for signal_id, action in (
                    (f"z-hold-{tag}", "HOLD"),
                    (last_skip, "NO_SIGNAL"),
                    (f"z-blocked-{tag}", "BLOCKED"),
                ):
                    _signal(session, version, lifecycle, signal_id, action, WHEN, block=block + 1)
                session.flush()
                assert _pending(session, skipped, block + 1, 10) == []
                assert (skipped.last_block, skipped.last_signal_id) == (block + 1, last_skip)
                again = run_once(session, only.account_id, limit=10)
                assert again.processed == 0
                assert again.last_signal_id == last_skip
            finally:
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


def _tag() -> str:
    return uuid.uuid4().hex[:12]


def _free_block(session: Session) -> int:
    """A block above every stored signal and block, so the worker does not read live rows."""
    signal_max = session.scalar(select(func.max(StrategySignal.as_of_block))) or 0
    block_max = session.scalar(select(func.max(Block.block_number))) or 0
    return int(max(signal_max, block_max)) + 500


def _policy(worker, tag: str, positions: int):
    """Risk decisions use a private version with every requirement flag on.

    The stored ``btrs-paper-policy-v1`` row is not read or changed. The new row
    is inserted in this test's transaction and removed by the rollback.
    """
    for name in FLAGS:
        setattr(worker, name, True)
    return stored_policy(worker, PaperRiskLimits(positions, False, f"exit-gate-{tag}"))


def _checkpoint(session: Session, watermark: int) -> None:
    """Point the shared registry cursor at the test window. The rollback puts it back."""
    row = session.get(StrategyCheckpoint, CONSUMER)
    if row is None:
        session.add(StrategyCheckpoint(consumer=CONSUMER, watermark_block=watermark, updated_at=WHEN))
    else:
        row.watermark_block = watermark
        row.updated_at = WHEN
    session.flush()


def _lifecycle(session: Session) -> int:
    netuid = int(session.scalar(select(func.max(SubnetLifecycle.netuid))) or 0) + 1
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


def _version(session: Session, name: str, moment: datetime = WHEN) -> StrategyVersion:
    session.add(Strategy(id=name, name=name, status="RESEARCH", validation_status="UNVALIDATED"))
    session.flush()
    version = StrategyVersion(strategy_id=name, version="0", code_hash=name, config_hash=name, created_at=moment)
    session.add(version)
    session.flush()
    session.add(StrategyRun(version_id=version.id, evaluated_at=moment, status="completed"))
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


def _book_exit(connection, session: Session, lifecycle: int, block: int, *, alpha_rao: int = 5_000) -> None:
    ensure_block_span(connection, block - 1, block + 1)
    digest = uuid.uuid4().hex
    session.add(
        Block(
            block_number=block,
            block_hash=f"0x{digest}{block:032x}",
            parent_hash=f"0x{block:064x}",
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
            size_rao=alpha_rao,
            model_version=MODEL_VERSION,
            quoted_at=WHEN,
            fee_rao=0,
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
