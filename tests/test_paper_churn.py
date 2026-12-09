"""A young paper position is not sold, and a just-closed netuid is not bought again.

The transaction rolls back. Ids and the policy version are unique. The database
name must end in ``_test``.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import LiquidityEstimate, SubnetLifecycle
from app.database.models.btps import PaperAttempt, PaperEntry
from app.database.models.btss import StrategySignal
from app.database.partitions import ensure_block_span
from app.paper.account import open_account, snapshot
from app.paper.boundary import authorize
from app.paper.churn import (
    MIN_HOLD_BLOCKS,
    REENTRY_COOLDOWN_BLOCKS,
    exit_is_forced,
)
from app.paper.policy import PaperRiskLimits, stored_policy
from app.paper.signal import propose
from app.paper.worker import arm, run_once
from app.strategy.validation import approve_strategy, validate_signal
from tests.test_paper_exit_gates import (
    TAO,
    WHEN,
    _checkpoint,
    _engine,
    _free_block,
    _lifecycle,
    _open,
    _signal,
    _tag,
    _version,
)
from tests.test_paper_exit_quote import _block, _enable, _store_plan
from app.workers.paper import _quote_plan
from app.database.models.btps import PaperAccount


def test_paper_has_no_forced_exit() -> None:
    assert MIN_HOLD_BLOCKS == 150
    assert REENTRY_COOLDOWN_BLOCKS == 300
    assert exit_is_forced(SimpleNamespace(action="SELL", block_reason="trend_reverse")) is False
    assert exit_is_forced(SimpleNamespace(action="REDUCE")) is False


def test_a_sell_inside_the_hold_is_deferred_and_fills_after(monkeypatch) -> None:
    tag = _tag()
    sell_id = f"a-sell-{tag}"
    buy_id = f"z-buy-{tag}"
    open_id = f"open-hold-{tag}"
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection, join_transaction_mode="create_savepoint")
                quote_max = session.scalar(
                    select(LiquidityEstimate.block_number).order_by(LiquidityEstimate.block_number.desc()).limit(1)
                )
                sell_block = max(_free_block(session), int(quote_max or 0) + 500)
                open_block = sell_block - 10
                ensure_block_span(connection, open_block - 1, open_block + MIN_HOLD_BLOCKS + 1)
                held = _lifecycle(session)
                other = _lifecycle(session)
                version = _version(session, f"churn-hold-{tag}")
                approve_strategy(session, version.id, "Nathan", "opens the held subnet", WHEN)
                account = open_account(session, f"churn-hold-{tag}", 100 * TAO, WHEN)
                authorize(session, "REALTIME_PAPER", account.account_id, f"churn-hold-{tag}")
                worker = arm(session, account.account_id, TAO, None, None, WHEN)
                worker.last_block = sell_block - 1
                worker.last_signal_id = ""
                _open(session, account.account_id, version, held, open_id, alpha=5_000)
                session.get(StrategySignal, open_id).as_of_block = open_block
                _signal(session, version, held, sell_id, "SELL", WHEN, block=sell_block, price=5_000_000)
                validate_signal(session, sell_id, "Nathan", WHEN + timedelta(hours=2), WHEN)
                _signal(session, version, other, buy_id, "BUY", WHEN, block=sell_block, price=5_000_000)
                validate_signal(session, buy_id, "Nathan", WHEN + timedelta(hours=2), WHEN)
                _block(session, sell_block)
                session.add(
                    LiquidityEstimate(
                        lifecycle_id=other,
                        block_number=sell_block,
                        direction="tao_to_alpha",
                        size_rao=TAO,
                        model_version="paper-v1",
                        output_rao=1_000,
                        slippage_rao=0,
                        stale=False,
                    )
                )
                _checkpoint(session, sell_block)
                session.flush()
                settings = SimpleNamespace(paper=SimpleNamespace(follow=SimpleNamespace(max_lag_blocks=150)))
                plan = _quote_plan(session, session.get(PaperAccount, account.account_id), settings)
                assert [item for item in plan if item.direction == "alpha_to_tao"] == []
                _enable(monkeypatch, worker, f"churn-hold-{tag}")
                monkeypatch.setattr("app.paper.signal.signal_outside_universe", lambda *_args, **_kwargs: False)
                run_once(session, account.account_id, limit=10)
                assert _attempt(session, sell_id) == "min_hold"
                assert _attempt(session, buy_id) is not None
                assert worker.last_signal_id == buy_id
                assert held in snapshot(session, account.account_id).alpha_rao
                _checkpoint(session, open_block + MIN_HOLD_BLOCKS)
                plan = _quote_plan(session, session.get(PaperAccount, account.account_id), settings)
                assert [(item.lifecycle_id, item.direction, item.size_rao) for item in plan if item.direction == "alpha_to_tao"] == [
                    (held, "alpha_to_tao", 5_000)
                ]
                _store_plan(session, plan)
                run_once(session, account.account_id, limit=10)
                assert _attempt(session, sell_id) == "approved"
                assert held not in snapshot(session, account.account_id).alpha_rao
                sold = session.scalar(
                    select(PaperEntry).where(
                        PaperEntry.account_id == account.account_id,
                        PaperEntry.kind == "sell",
                        PaperEntry.lifecycle_id == held,
                    )
                )
                assert sold is not None and int(sold.alpha_rao) == 5_000
                assert worker.execution_enabled is False
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_a_forced_exit_bypasses_the_hold(monkeypatch) -> None:
    tag = _tag()
    sell_id = f"sell-forced-{tag}"
    open_id = f"open-forced-{tag}"
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection, join_transaction_mode="create_savepoint")
                sell_block = _free_block(session) + 20
                open_block = sell_block - 5
                ensure_block_span(connection, open_block - 1, sell_block + 1)
                held = _lifecycle(session)
                version = _version(session, f"churn-forced-{tag}")
                approve_strategy(session, version.id, "Nathan", "opens the held subnet", WHEN)
                account = open_account(session, f"churn-forced-{tag}", 100 * TAO, WHEN)
                arm(session, account.account_id, TAO, None, None, WHEN)
                _open(session, account.account_id, version, held, open_id, alpha=5_000)
                session.get(StrategySignal, open_id).as_of_block = open_block
                _signal(session, version, held, sell_id, "SELL", WHEN, block=sell_block, price=5_000_000)
                validate_signal(session, sell_id, "Nathan", WHEN + timedelta(hours=2), WHEN)
                _block(session, sell_block)
                session.add(
                    LiquidityEstimate(
                        lifecycle_id=held,
                        block_number=sell_block,
                        direction="alpha_to_tao",
                        size_rao=5_000,
                        model_version="paper-v1",
                        output_rao=TAO,
                        slippage_rao=0,
                        stale=False,
                    )
                )
                _checkpoint(session, sell_block)
                worker = arm(session, account.account_id, TAO, None, None, WHEN)
                for name in (
                    "enforce_reserve",
                    "require_expiry",
                    "require_quote",
                    "require_regime",
                    "require_correlation",
                    "require_volatility",
                    "require_drawdown",
                ):
                    setattr(worker, name, True)
                policy = stored_policy(worker, PaperRiskLimits(8, False, f"churn-forced-{tag}"))
                monkeypatch.setattr("app.paper.churn.exit_is_forced", lambda _signal: True)
                proposal = propose(session, policy, account.account_id, sell_id, WHEN + timedelta(minutes=1), TAO, None)
                assert proposal.reason == "approved"
                assert proposal.execution_enabled is False
                assert held not in snapshot(session, account.account_id).alpha_rao
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_a_rebuy_inside_the_cooldown_is_rejected_and_a_later_or_other_buy_is_not(monkeypatch) -> None:
    tag = _tag()
    sell_id = f"sell-cool-{tag}"
    open_id = f"open-cool-{tag}"
    early_id = f"buy-early-{tag}"
    other_id = f"buy-other-{tag}"
    late_id = f"buy-late-{tag}"
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection, join_transaction_mode="create_savepoint")
                sell_block = _free_block(session) + 40
                open_block = sell_block - MIN_HOLD_BLOCKS
                late_block = sell_block + REENTRY_COOLDOWN_BLOCKS
                ensure_block_span(connection, open_block - 1, late_block + 1)
                held = _lifecycle(session)
                other = _lifecycle(session)
                version = _version(session, f"churn-cool-{tag}")
                approve_strategy(session, version.id, "Nathan", "opens then rebuys", WHEN)
                account = open_account(session, f"churn-cool-{tag}", 100 * TAO, WHEN)
                arm(session, account.account_id, TAO, None, None, WHEN)
                _open(session, account.account_id, version, held, open_id, alpha=5_000)
                session.get(StrategySignal, open_id).as_of_block = open_block
                _signal(session, version, held, sell_id, "SELL", WHEN, block=sell_block, price=5_000_000)
                validate_signal(session, sell_id, "Nathan", WHEN + timedelta(hours=2), WHEN)
                _block(session, sell_block)
                _block(session, sell_block + 1)
                _block(session, late_block)
                session.add(
                    LiquidityEstimate(
                        lifecycle_id=held,
                        block_number=sell_block,
                        direction="alpha_to_tao",
                        size_rao=5_000,
                        model_version="paper-v1",
                        output_rao=TAO,
                        slippage_rao=0,
                        stale=False,
                    )
                )
                for lifecycle, block in ((held, sell_block + 1), (held, late_block)):
                    session.add(
                        LiquidityEstimate(
                            lifecycle_id=lifecycle,
                            block_number=block,
                            direction="tao_to_alpha",
                            size_rao=TAO,
                            model_version="paper-v1",
                            output_rao=1_000,
                            slippage_rao=0,
                            stale=False,
                        )
                    )
                _checkpoint(session, sell_block)
                worker = arm(session, account.account_id, TAO, None, None, WHEN)
                worker.risk_budget = Decimal("0.01")
                worker.stop_distance = Decimal("0.05")
                worker.enforce_reserve = False
                worker.require_expiry = True
                worker.require_quote = True
                worker.require_regime = False
                worker.require_correlation = False
                worker.require_volatility = False
                worker.require_drawdown = False
                policy = stored_policy(worker, PaperRiskLimits(8, False, f"churn-cool-{tag}"))
                monkeypatch.setattr("app.paper.signal.signal_outside_universe", lambda *_args, **_kwargs: False)
                closed = propose(session, policy, account.account_id, sell_id, WHEN + timedelta(minutes=1), TAO, None)
                assert closed.reason == "approved"
                assert held not in snapshot(session, account.account_id).alpha_rao
                _signal(session, version, held, early_id, "BUY", WHEN, block=sell_block + 1, price=5_000_000)
                _signal(session, version, other, other_id, "BUY", WHEN, block=sell_block + 1, price=5_000_000)
                validate_signal(session, early_id, "Nathan", WHEN + timedelta(hours=2), WHEN)
                validate_signal(session, other_id, "Nathan", WHEN + timedelta(hours=2), WHEN)
                _checkpoint(session, sell_block + 1)
                early = propose(session, policy, account.account_id, early_id, WHEN + timedelta(minutes=2), TAO, None)
                other_buy = propose(session, policy, account.account_id, other_id, WHEN + timedelta(minutes=2), TAO, None)
                assert early.reason == "reentry_cooldown"
                assert early.reason != "position_limit"
                assert other_buy.reason != "reentry_cooldown"
                assert session.get(SubnetLifecycle, other).netuid != session.get(SubnetLifecycle, held).netuid
                _signal(session, version, held, late_id, "BUY", WHEN, block=late_block, price=5_000_000)
                validate_signal(session, late_id, "Nathan", WHEN + timedelta(hours=2), WHEN)
                _checkpoint(session, late_block)
                late = propose(session, policy, account.account_id, late_id, WHEN + timedelta(minutes=3), TAO, None)
                assert late.reason == "approved"
                assert late.execution_enabled is False
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def _attempt(session: Session, signal_id: str) -> str | None:
    row = session.scalar(select(PaperAttempt).where(PaperAttempt.signal_id == signal_id))
    return None if row is None else row.reason
