"""A young paper position is not sold, and a just-closed netuid is not bought again.

The transaction rolls back. Ids and the policy version are unique. The database
name must end in ``_test``.
"""

from __future__ import annotations

import logging
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics.liquidity import MODEL_VERSION
from app.database.models import LiquidityEstimate, SubnetLifecycle, SubnetPoolSnapshot
from app.database.models.btps import PaperAttempt, PaperEntry
from app.database.models.btss import StrategySignal
from app.database.partitions import ensure_block_span
from app.paper.account import open_account, snapshot
from app.paper.boundary import authorize
from app.paper.churn import (
    MIN_HOLD_BLOCKS,
    REENTRY_COOLDOWN_BLOCKS,
    exit_is_forced,
    min_hold_blocks,
    reentry_cooldown_blocks,
)
from app.paper.policy import PaperRiskLimits, stored_policy
from app.paper.recheck import recheck_unvalidated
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
from tests.test_paper_exit_quote import _block, _enable
from app.workers.paper import _quote_plan
from app.database.models.btps import PaperAccount


pytestmark = pytest.mark.usefixtures("paper_fixture_clock")


def test_paper_has_no_forced_exit() -> None:
    assert MIN_HOLD_BLOCKS == 300
    assert REENTRY_COOLDOWN_BLOCKS == 900
    assert min_hold_blocks() == 300
    assert reentry_cooldown_blocks() == 900
    assert exit_is_forced(SimpleNamespace(action="SELL", block_reason="trend_reverse")) is False
    assert exit_is_forced(SimpleNamespace(action="REDUCE")) is False


def test_hold_and_cooldown_read_env_overrides(monkeypatch, caplog) -> None:
    monkeypatch.delenv("BTIS_PAPER_MIN_HOLD_BLOCKS", raising=False)
    monkeypatch.delenv("BTIS_PAPER_REENTRY_COOLDOWN_BLOCKS", raising=False)
    assert min_hold_blocks() == MIN_HOLD_BLOCKS
    assert reentry_cooldown_blocks() == REENTRY_COOLDOWN_BLOCKS
    monkeypatch.setenv("BTIS_PAPER_MIN_HOLD_BLOCKS", "12")
    monkeypatch.setenv("BTIS_PAPER_REENTRY_COOLDOWN_BLOCKS", "0")
    assert min_hold_blocks() == 12
    assert reentry_cooldown_blocks() == 0
    monkeypatch.setenv("BTIS_PAPER_MIN_HOLD_BLOCKS", "-4")
    monkeypatch.setenv("BTIS_PAPER_REENTRY_COOLDOWN_BLOCKS", "soon")
    churn_log = logging.getLogger("btis.paper.churn")
    monkeypatch.setattr(churn_log, "disabled", False)
    with caplog.at_level(logging.WARNING, logger="btis.paper.churn"):
        assert min_hold_blocks() == MIN_HOLD_BLOCKS
        assert reentry_cooldown_blocks() == REENTRY_COOLDOWN_BLOCKS
    assert "BTIS_PAPER_MIN_HOLD_BLOCKS" in caplog.text
    assert "BTIS_PAPER_REENTRY_COOLDOWN_BLOCKS" in caplog.text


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
                        model_version=MODEL_VERSION,
                        quoted_at=WHEN,
                        fee_rao=0,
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
                _checkpoint(session, open_block + MIN_HOLD_BLOCKS + 50)
                plan = _quote_plan(session, session.get(PaperAccount, account.account_id), settings)
                assert [item for item in plan if item.direction == "alpha_to_tao"] == []
                run_once(session, account.account_id, limit=10)
                assert _attempt(session, sell_id) == "min_hold"
                assert held in snapshot(session, account.account_id).alpha_rao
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
                        model_version=MODEL_VERSION,
                        quoted_at=WHEN,
                        fee_rao=0,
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
                        model_version=MODEL_VERSION,
                        quoted_at=WHEN,
                        fee_rao=0,
                        output_rao=TAO,
                        slippage_rao=0,
                        stale=False,
                    )
                )
                for lifecycle, block in ((held, sell_block + 1), (held, late_block)):
                    session.add(SubnetPoolSnapshot(lifecycle_id=lifecycle, block_number=block, spot_price_rao=5_000_000))
                    session.add(
                        LiquidityEstimate(
                            lifecycle_id=lifecycle,
                            block_number=block,
                            direction="tao_to_alpha",
                            size_rao=TAO,
                            model_version=MODEL_VERSION,
                            quoted_at=WHEN,
                            fee_rao=0,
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


@pytest.mark.parametrize("gap", [1, 3])
def test_a_sell_one_or_three_blocks_after_the_buy_is_quoted_at_its_block_and_fills(monkeypatch, gap: int) -> None:
    tag = _tag()
    sell_id = f"a-sell-{gap}-{tag}"
    open_id = f"open-gap-{gap}-{tag}"
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection, join_transaction_mode="create_savepoint")
                quote_max = session.scalar(
                    select(LiquidityEstimate.block_number).order_by(LiquidityEstimate.block_number.desc()).limit(1)
                )
                open_block = max(_free_block(session), int(quote_max or 0) + 800) + gap * 20
                sell_block = open_block + gap
                held_for = min_hold_blocks()
                later = open_block + held_for + gap + 1
                ensure_block_span(connection, open_block - 1, later + 1)
                held = _lifecycle(session)
                version = _version(session, f"churn-gap-{gap}-{tag}")
                approve_strategy(session, version.id, "Nathan", "opens the held subnet", WHEN)
                account = open_account(session, f"churn-gap-{gap}-{tag}", 100 * TAO, WHEN)
                authorize(session, "REALTIME_PAPER", account.account_id, f"churn-gap-{gap}-{tag}")
                worker = arm(session, account.account_id, TAO, None, None, WHEN)
                _open(session, account.account_id, version, held, open_id, alpha=5_000)
                session.get(StrategySignal, open_id).as_of_block = open_block
                worker.last_block = open_block
                worker.last_signal_id = open_id
                _signal(session, version, held, sell_id, "SELL", WHEN, block=sell_block, price=5_000_000)
                validate_signal(session, sell_id, "Nathan", WHEN + timedelta(hours=2), WHEN)
                _block(session, sell_block)
                _checkpoint(session, sell_block)
                session.flush()
                settings = SimpleNamespace(paper=SimpleNamespace(follow=SimpleNamespace(max_lag_blocks=150)))
                paper = session.get(PaperAccount, account.account_id)
                _enable(monkeypatch, worker, f"churn-gap-{gap}-{tag}")
                run_once(session, account.account_id, limit=10)
                assert _attempt(session, sell_id) == "min_hold"
                assert _quote_plan(session, paper, settings) == []
                _checkpoint(session, later)
                assert _quote_plan(session, paper, settings) == []
                run_once(session, account.account_id, limit=10)
                assert _attempt(session, sell_id) == "min_hold"
                assert held in snapshot(session, account.account_id).alpha_rao
                assert worker.execution_enabled is False
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_a_cooldown_buy_requests_no_quote_and_does_not_hold_the_pass(monkeypatch) -> None:
    tag = _tag()
    sell_id = f"sell-nq-{tag}"
    open_id = f"open-nq-{tag}"
    cool_id = f"a-cool-{tag}"
    other_id = f"z-other-{tag}"
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection, join_transaction_mode="create_savepoint")
                sell_block = _free_block(session) + 60
                open_block = sell_block - min_hold_blocks()
                buy_block = sell_block + 1
                ensure_block_span(connection, open_block - 1, buy_block + 1)
                held = _lifecycle(session)
                other = _lifecycle(session)
                version = _version(session, f"churn-nq-{tag}")
                approve_strategy(session, version.id, "Nathan", "opens then cools", WHEN)
                account = open_account(session, f"churn-nq-{tag}", 100 * TAO, WHEN)
                authorize(session, "REALTIME_PAPER", account.account_id, f"churn-nq-{tag}")
                worker = arm(session, account.account_id, TAO, None, None, WHEN)
                _open(session, account.account_id, version, held, open_id, alpha=5_000)
                session.get(StrategySignal, open_id).as_of_block = open_block
                _signal(session, version, held, sell_id, "SELL", WHEN, block=sell_block, price=5_000_000)
                validate_signal(session, sell_id, "Nathan", WHEN + timedelta(hours=2), WHEN)
                _block(session, sell_block)
                _block(session, buy_block)
                session.add(
                    LiquidityEstimate(
                        lifecycle_id=held,
                        block_number=sell_block,
                        direction="alpha_to_tao",
                        size_rao=5_000,
                        model_version=MODEL_VERSION,
                        quoted_at=WHEN,
                        fee_rao=0,
                        output_rao=TAO,
                        slippage_rao=0,
                        stale=False,
                    )
                )
                session.add(
                    LiquidityEstimate(
                        lifecycle_id=other,
                        block_number=buy_block,
                        direction="tao_to_alpha",
                        size_rao=TAO,
                        model_version=MODEL_VERSION,
                        quoted_at=WHEN,
                        fee_rao=0,
                        output_rao=1_000,
                        slippage_rao=0,
                        stale=False,
                    )
                )
                _checkpoint(session, sell_block)
                worker.risk_budget = Decimal("0.01")
                worker.stop_distance = Decimal("0.05")
                worker.enforce_reserve = False
                worker.require_expiry = True
                worker.require_quote = True
                worker.require_regime = False
                worker.require_correlation = False
                worker.require_volatility = False
                worker.require_drawdown = False
                policy = stored_policy(worker, PaperRiskLimits(8, False, f"churn-nq-{tag}"))
                monkeypatch.setattr("app.paper.signal.signal_outside_universe", lambda *_args, **_kwargs: False)
                monkeypatch.setattr(
                    "app.paper.worker.PaperRiskLimits",
                    lambda _positions, _scale, _version: PaperRiskLimits(8, False, f"churn-nq-{tag}"),
                )
                closed = propose(session, policy, account.account_id, sell_id, WHEN + timedelta(minutes=1), TAO, None)
                assert closed.reason == "approved"
                _signal(session, version, held, cool_id, "BUY", WHEN, block=buy_block, price=5_000_000)
                _signal(session, version, other, other_id, "BUY", WHEN, block=buy_block, price=5_000_000)
                validate_signal(session, cool_id, "Nathan", WHEN + timedelta(hours=2), WHEN)
                validate_signal(session, other_id, "Nathan", WHEN + timedelta(hours=2), WHEN)
                _checkpoint(session, buy_block)
                worker.last_block = sell_block
                worker.last_signal_id = ""
                session.flush()
                settings = SimpleNamespace(paper=SimpleNamespace(follow=SimpleNamespace(max_lag_blocks=150)))
                plan = _quote_plan(session, session.get(PaperAccount, account.account_id), settings)
                assert [item for item in plan if item.lifecycle_id == held] == []
                run_once(session, account.account_id, limit=10)
                assert _attempt(session, cool_id) == "reentry_cooldown"
                assert _attempt(session, other_id) is not None
                assert worker.last_signal_id == other_id
                assert worker.execution_enabled is False
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_a_deferred_reduce_below_the_lag_floor_loses_to_a_newer_exit() -> None:
    tag = _tag()
    reduce_id = f"a-reduce-{tag}"
    newer_id = f"z-sell-{tag}"
    open_id = f"open-old-{tag}"
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection, join_transaction_mode="create_savepoint")
                open_block = _free_block(session) + 50
                reduce_block = open_block + 1
                watermark = open_block + min_hold_blocks() + 20
                ensure_block_span(connection, open_block - 1, watermark + 1)
                held = _lifecycle(session)
                version = _version(session, f"churn-old-{tag}")
                approve_strategy(session, version.id, "Nathan", "opens the held subnet", WHEN)
                account = open_account(session, f"churn-old-{tag}", 100 * TAO, WHEN)
                authorize(session, "REALTIME_PAPER", account.account_id, f"churn-old-{tag}")
                worker = arm(session, account.account_id, TAO, None, None, WHEN)
                _open(session, account.account_id, version, held, open_id, alpha=5_000)
                session.get(StrategySignal, open_id).as_of_block = open_block
                _signal(session, version, held, reduce_id, "REDUCE", WHEN, block=reduce_block, price=5_000_000)
                _signal(session, version, held, newer_id, "SELL", WHEN, block=watermark, price=5_000_000)
                validate_signal(session, reduce_id, "Nathan", WHEN + timedelta(hours=2), WHEN)
                validate_signal(session, newer_id, "Nathan", WHEN + timedelta(hours=2), WHEN)
                _block(session, reduce_block)
                _block(session, watermark)
                session.add(
                    PaperAttempt(
                        account_id=account.account_id,
                        signal_id=reduce_id,
                        block_number=reduce_block,
                        reason="min_hold",
                    )
                )
                session.add(
                    LiquidityEstimate(
                        lifecycle_id=held,
                        block_number=reduce_block,
                        direction="alpha_to_tao",
                        size_rao=5_000,
                        model_version=MODEL_VERSION,
                        quoted_at=WHEN,
                        fee_rao=0,
                        output_rao=TAO,
                        slippage_rao=0,
                        stale=False,
                    )
                )
                _checkpoint(session, watermark)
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
                policy = stored_policy(worker, PaperRiskLimits(8, False, f"churn-old-{tag}"))
                session.flush()
                settings = SimpleNamespace(paper=SimpleNamespace(follow=SimpleNamespace(max_lag_blocks=150)))
                plan = _quote_plan(session, session.get(PaperAccount, account.account_id), settings)
                assert [(item.lifecycle_id, item.block_number, item.direction, item.size_rao) for item in plan] == [
                    (held, watermark, "alpha_to_tao", 5_000)
                ]
                recheck_unvalidated(
                    session,
                    account.account_id,
                    policy,
                    TAO,
                    watermark=watermark,
                    max_lag_blocks=150,
                    returns_for=lambda _session, _signal, _cache: (lambda: None),
                )
                assert _attempt(session, reduce_id) == "superseded"
                assert session.get(StrategySignal, reduce_id).validation_status == "EXPIRED"
                sold = session.scalar(
                    select(PaperEntry).where(
                        PaperEntry.account_id == account.account_id,
                        PaperEntry.kind == "sell",
                        PaperEntry.lifecycle_id == held,
                    )
                )
                assert sold is None
                assert held in snapshot(session, account.account_id).alpha_rao
                assert worker.execution_enabled is False
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_reentry_uses_the_buy_block_and_rejects_a_same_block_rebuy(monkeypatch) -> None:
    tag = _tag()
    sell_id = f"sell-gap-{tag}"
    open_id = f"open-gap-{tag}"
    same_id = f"buy-same-{tag}"
    soon_id = f"buy-275-{tag}"
    late_id = f"buy-900-{tag}"
    retry_id = f"buy-retry-{tag}"
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection, join_transaction_mode="create_savepoint")
                sell_block = _free_block(session) + 80
                open_block = sell_block - min_hold_blocks()
                soon_block = sell_block + 275
                late_block = sell_block + reentry_cooldown_blocks()
                ensure_block_span(connection, open_block - 1, late_block + 1)
                held = _lifecycle(session)
                version = _version(session, f"churn-sig-{tag}")
                approve_strategy(session, version.id, "Nathan", "opens then waits", WHEN)
                account = open_account(session, f"churn-sig-{tag}", 100 * TAO, WHEN)
                arm(session, account.account_id, TAO, None, None, WHEN)
                _open(session, account.account_id, version, held, open_id, alpha=5_000)
                session.get(StrategySignal, open_id).as_of_block = open_block
                _signal(session, version, held, sell_id, "SELL", WHEN, block=sell_block, price=5_000_000)
                validate_signal(session, sell_id, "Nathan", WHEN + timedelta(hours=2), WHEN)
                for number in (sell_block, soon_block, late_block):
                    _block(session, number)
                session.add(
                    LiquidityEstimate(
                        lifecycle_id=held,
                        block_number=sell_block,
                        direction="alpha_to_tao",
                        size_rao=5_000,
                        model_version=MODEL_VERSION,
                        quoted_at=WHEN,
                        fee_rao=0,
                        output_rao=TAO,
                        slippage_rao=0,
                        stale=False,
                    )
                )
                for block in (sell_block, soon_block, late_block):
                    session.add(SubnetPoolSnapshot(lifecycle_id=held, block_number=block, spot_price_rao=5_000_000))
                    session.add(
                        LiquidityEstimate(
                            lifecycle_id=held,
                            block_number=block,
                            direction="tao_to_alpha",
                            size_rao=TAO,
                            model_version=MODEL_VERSION,
                            quoted_at=WHEN,
                            fee_rao=0,
                            output_rao=1_000,
                            slippage_rao=0,
                            stale=False,
                        )
                    )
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
                policy = stored_policy(worker, PaperRiskLimits(8, False, f"churn-sig-{tag}"))
                monkeypatch.setattr("app.paper.signal.signal_outside_universe", lambda *_args, **_kwargs: False)
                _checkpoint(session, late_block)
                closed = propose(session, policy, account.account_id, sell_id, WHEN + timedelta(minutes=1), TAO, None)
                assert closed.reason == "approved"
                _signal(session, version, held, same_id, "BUY", WHEN, block=sell_block, price=5_000_000)
                _signal(session, version, held, soon_id, "BUY", WHEN, block=soon_block, price=5_000_000)
                _signal(session, version, held, late_id, "BUY", WHEN, block=late_block, price=5_000_000)
                _signal(session, version, held, retry_id, "BUY", WHEN, block=soon_block, price=5_000_000)
                for signal_id in (same_id, soon_id, late_id, retry_id):
                    validate_signal(session, signal_id, "Nathan", WHEN + timedelta(hours=2), WHEN)
                session.add(
                    PaperAttempt(
                        account_id=account.account_id,
                        signal_id=retry_id,
                        block_number=soon_block,
                        reason="unvalidated",
                    )
                )
                session.get(StrategySignal, retry_id).validation_status = "VALIDATED"
                session.flush()
                same = propose(session, policy, account.account_id, same_id, WHEN + timedelta(minutes=2), TAO, None)
                soon = propose(session, policy, account.account_id, soon_id, WHEN + timedelta(minutes=2), TAO, None)
                retried = recheck_unvalidated(
                    session,
                    account.account_id,
                    policy,
                    TAO,
                    watermark=late_block,
                    max_lag_blocks=reentry_cooldown_blocks(),
                    returns_for=lambda _session, _signal, _cache: (lambda: None),
                )
                late = propose(session, policy, account.account_id, late_id, WHEN + timedelta(minutes=3), TAO, None)
                assert same.reason == "reentry_cooldown"
                assert soon.reason == "reentry_cooldown"
                assert late.reason == "approved"
                assert retried == 1
                assert _attempt(session, retry_id) == "reentry_cooldown"
                assert late.execution_enabled is False
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_min_hold_uses_the_sell_block_not_the_watermark(monkeypatch) -> None:
    tag = _tag()
    early_id = f"sell-125-{tag}"
    ready_id = f"sell-300-{tag}"
    open_id = f"open-hold2-{tag}"
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection, join_transaction_mode="create_savepoint")
                open_block = _free_block(session) + 30
                early_block = open_block + 125
                ready_block = open_block + min_hold_blocks()
                watermark = open_block + min_hold_blocks() + 200
                ensure_block_span(connection, open_block - 1, watermark + 1)
                held = _lifecycle(session)
                version = _version(session, f"churn-hold2-{tag}")
                approve_strategy(session, version.id, "Nathan", "opens and waits", WHEN)
                account = open_account(session, f"churn-hold2-{tag}", 100 * TAO, WHEN)
                arm(session, account.account_id, TAO, None, None, WHEN)
                _open(session, account.account_id, version, held, open_id, alpha=5_000)
                session.get(StrategySignal, open_id).as_of_block = open_block
                _signal(session, version, held, early_id, "SELL", WHEN, block=early_block, price=5_000_000)
                _signal(session, version, held, ready_id, "SELL", WHEN, block=ready_block, price=5_000_000)
                validate_signal(session, early_id, "Nathan", WHEN + timedelta(hours=2), WHEN)
                validate_signal(session, ready_id, "Nathan", WHEN + timedelta(hours=2), WHEN)
                _block(session, early_block)
                _block(session, ready_block)
                session.add(
                    LiquidityEstimate(
                        lifecycle_id=held,
                        block_number=ready_block,
                        direction="alpha_to_tao",
                        size_rao=5_000,
                        model_version=MODEL_VERSION,
                        quoted_at=WHEN,
                        fee_rao=0,
                        output_rao=TAO,
                        slippage_rao=0,
                        stale=False,
                    )
                )
                _checkpoint(session, watermark)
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
                policy = stored_policy(worker, PaperRiskLimits(8, False, f"churn-hold2-{tag}"))
                early = propose(session, policy, account.account_id, early_id, WHEN + timedelta(minutes=1), TAO, None)
                ready = propose(session, policy, account.account_id, ready_id, WHEN + timedelta(minutes=1), TAO, None)
                assert early.reason == "min_hold"
                assert ready.reason == "approved"
                assert held not in snapshot(session, account.account_id).alpha_rao
                assert ready.execution_enabled is False
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def _attempt(session: Session, signal_id: str) -> str | None:
    row = session.scalar(select(PaperAttempt).where(PaperAttempt.signal_id == signal_id))
    return None if row is None else row.reason
