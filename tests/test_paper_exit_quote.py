"""A held validated SELL is quoted in alpha and then filled.

The chain client is replaced. The transaction rolls back. Ids and the policy
version are unique, and the database name must end in ``_test``.
"""

from __future__ import annotations

import uuid
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics.liquidity import MODEL_VERSION, RuntimeQuote
from app.database.models import Block, LiquidityEstimate, SubnetLifecycle, SubnetPoolSnapshot
from app.database.models.btss import StrategySignal, StrategyVersion
from app.database.models.btps import PaperAccount, PaperAttempt, PaperEntry, PaperReservation
from app.database.partitions import ensure_block_span
from app.paper.account import open_account, snapshot
from app.paper.boundary import authorize
from app.paper.policy import PaperRiskLimits
from app.paper.quotes import QUOTE_HOLD_PASSES, fetch_then_store, note_quote_hold, quote_hold_progress, reset_quote_holds
from app.paper.recheck import recheck_unvalidated
from app.paper.worker import arm, run_once
from app.strategy.validation import approve_strategy, revoke_strategy, validate_signal
from app.workers.backtest import _store
from app.workers.paper import _quote_plan
from tests.test_paper_exit_gates import (
    SELL,
    TAO,
    WHEN,
    _checkpoint,
    _engine,
    _free_block,
    _lifecycle,
    _open,
    _signal,
    _policy,
    _tag,
    _version,
)
from tests.test_paper_skip_held_exit import _assert_sell_fill


pytestmark = pytest.mark.usefixtures("paper_fixture_clock")


def test_a_quoted_held_sell_fills_alpha_for_tao(monkeypatch) -> None:
    tag = _tag()
    sell_id = f"sell-quote-{tag}"
    flat_id = f"sell-flat-{tag}"
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection, join_transaction_mode="create_savepoint")
                quote_max = session.scalar(
                    select(LiquidityEstimate.block_number).order_by(LiquidityEstimate.block_number.desc()).limit(1)
                )
                block = max(_free_block(session), int(quote_max or 0) + 500)
                ensure_block_span(connection, block - 1, block + 1)
                held = _lifecycle(session)
                other = _lifecycle(session)
                netuid = session.get(SubnetLifecycle, held).netuid
                version = _version(session, f"exit-quote-{tag}")
                approve_strategy(session, version.id, "Nathan", "opens the held subnet", WHEN)
                account = open_account(session, f"exit-quote-{tag}", 100 * TAO, WHEN)
                authorize(session, "REALTIME_PAPER", account.account_id, f"exit-quote-{tag}")
                worker = arm(session, account.account_id, SELL, None, None, WHEN)
                worker.last_block = block - 1
                worker.last_signal_id = ""
                _open(session, account.account_id, version, held, f"open-quote-{tag}", alpha=5_000)
                _signal(session, version, held, sell_id, "SELL", WHEN, block=block, price=5_000_000)
                _signal(session, version, other, flat_id, "SELL", WHEN, block=block, price=5_000_000)
                validate_signal(session, sell_id, "Nathan", WHEN + timedelta(hours=2), WHEN)
                validate_signal(session, flat_id, "Nathan", WHEN + timedelta(hours=2), WHEN)
                _block(session, block)
                _checkpoint(session, block)
                session.flush()
                settings = SimpleNamespace(paper=SimpleNamespace(follow=SimpleNamespace(max_lag_blocks=150)))
                plan = _quote_plan(session, session.get(PaperAccount, account.account_id), settings)
                assert [(item.lifecycle_id, item.netuid, item.block_number, item.direction, item.size_rao) for item in plan] == [
                    (held, netuid, block, "alpha_to_tao", 5_000)
                ]

                def fetch(requests):
                    return {request: RuntimeQuote(TAO, 0, 0) for request in requests}

                def store(results) -> int:
                    _store(session, results, WHEN)
                    return sum(1 for quote in results.values() if quote is not None)

                stored, failed = fetch_then_store(plan, fetch, store)
                assert (stored, failed) == (1, 0)
                before = snapshot(session, account.account_id)
                monkeypatch.setattr(
                    "app.paper.worker.PaperRiskLimits",
                    lambda positions, scale, _version: PaperRiskLimits(positions, scale, f"exit-quote-{tag}"),
                )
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
                passed = run_once(session, account.account_id, limit=10)
                assert passed.processed >= 1
                assert passed.execution_enabled is False
                _assert_sell_fill(session, account.account_id, held, before)
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_an_exit_without_a_quote_waits_and_fills_on_the_next_pass(monkeypatch) -> None:
    reset_quote_holds()
    tag = _tag()
    sell_id = f"sell-wait-{tag}"
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection, join_transaction_mode="create_savepoint")
                block, held, account, worker = _held_sell(session, tag, sell_id, requested=SELL, alpha=5_000)
                _enable(monkeypatch, worker, f"exit-wait-{tag}")
                waiting = run_once(session, account.account_id, limit=10)
                assert waiting.processed == 0
                assert worker.last_block == block - 1
                assert session.scalar(select(PaperAttempt).where(PaperAttempt.signal_id == sell_id)) is None
                settings = SimpleNamespace(paper=SimpleNamespace(follow=SimpleNamespace(max_lag_blocks=150)))
                plan = _quote_plan(session, session.get(PaperAccount, account.account_id), settings)
                assert [(item.lifecycle_id, item.block_number, item.direction, item.size_rao) for item in plan] == [
                    (held, block, "alpha_to_tao", 5_000)
                ]
                _store_plan(session, plan)
                before = snapshot(session, account.account_id)
                run_once(session, account.account_id, limit=10)
                _assert_sell_fill(session, account.account_id, held, before)
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_only_the_newest_approved_exit_on_a_lifecycle_is_quoted() -> None:
    tag = _tag()
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection, join_transaction_mode="create_savepoint")
                block, held, account, _worker = _held_sell(session, tag, f"sell-new-{tag}", requested=SELL, alpha=5_000, extra_block=-5)
                revoked_life = _lifecycle(session)
                revoked = _version(session, f"exit-revoked-{tag}")
                approve_strategy(session, revoked.id, "Nathan", "opened then revoked", WHEN)
                _open(session, account.account_id, revoked, revoked_life, f"open-revoked-{tag}", alpha=5_000)
                _signal(session, revoked, revoked_life, f"sell-revoked-{tag}", "SELL", WHEN, block=block, price=5_000_000)
                validate_signal(session, f"sell-revoked-{tag}", "Nathan", WHEN + timedelta(hours=2), WHEN)
                revoke_strategy(session, revoked.id, "Nathan", "revoked", WHEN + timedelta(minutes=1))
                settings = SimpleNamespace(paper=SimpleNamespace(follow=SimpleNamespace(max_lag_blocks=150)))
                plan = _quote_plan(session, session.get(PaperAccount, account.account_id), settings)
                assert [(item.lifecycle_id, item.block_number) for item in plan] == [(held, block)]
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_a_sell_exits_every_held_alpha_rao(monkeypatch) -> None:
    tag = _tag()
    dust = 800
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection, join_transaction_mode="create_savepoint")
                block, held, account, worker = _held_sell(session, tag, f"sell-dust-{tag}", requested=5_000, alpha=dust)
                settings = SimpleNamespace(paper=SimpleNamespace(follow=SimpleNamespace(max_lag_blocks=150)))
                plan = _quote_plan(session, session.get(PaperAccount, account.account_id), settings)
                assert [item.size_rao for item in plan] == [dust]
                _store_plan(session, plan)
                before = snapshot(session, account.account_id)
                _enable(monkeypatch, worker, f"exit-dust-{tag}")
                run_once(session, account.account_id, limit=10)
                after = snapshot(session, account.account_id)
                assert held not in after.alpha_rao
                assert after.tao_rao == before.tao_rao + TAO
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_a_sell_of_150_alpha_closes_the_position_and_frees_the_slot(monkeypatch) -> None:
    tag = _tag()
    sell_id = f"a-sell-{tag}"
    buy_id = f"z-buy-{tag}"
    held_alpha = 150 * TAO
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection, join_transaction_mode="create_savepoint")
                block, held, account, worker = _held_sell(session, tag, sell_id, requested=TAO, alpha=held_alpha)
                other = _lifecycle(session)
                sell = session.get(StrategySignal, sell_id)
                version = session.get(StrategyVersion, sell.version_id)
                _signal(session, version, other, buy_id, "BUY", WHEN, block=block, price=5_000_000)
                validate_signal(session, buy_id, "Nathan", WHEN + timedelta(hours=2), WHEN)
                session.add(SubnetPoolSnapshot(lifecycle_id=other, block_number=block, spot_price_rao=5_000_000))
                session.add(
                    LiquidityEstimate(
                        lifecycle_id=other,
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
                settings = SimpleNamespace(paper=SimpleNamespace(follow=SimpleNamespace(max_lag_blocks=150)))
                plan = _quote_plan(session, session.get(PaperAccount, account.account_id), settings)
                assert [(item.lifecycle_id, item.direction, item.size_rao) for item in plan] == [
                    (held, "alpha_to_tao", held_alpha)
                ]
                _store_plan(session, plan)
                before = snapshot(session, account.account_id)
                _enable_one_slot(monkeypatch, worker, f"exit-close-{tag}")
                passed = run_once(session, account.account_id, limit=10)
                after = snapshot(session, account.account_id)
                sold = session.scalar(
                    select(PaperEntry).where(
                        PaperEntry.account_id == account.account_id,
                        PaperEntry.kind == "sell",
                        PaperEntry.lifecycle_id == held,
                    )
                )
                bought = session.scalar(
                    select(PaperEntry).where(
                        PaperEntry.account_id == account.account_id,
                        PaperEntry.kind == "buy",
                        PaperEntry.lifecycle_id == other,
                    )
                )
                assert sold is not None and int(sold.alpha_rao) == held_alpha
                assert int(sold.tao_rao) == TAO
                assert held not in after.alpha_rao
                assert _attempt(session, buy_id) == "approved"
                assert bought is not None and int(bought.tao_rao) == TAO
                assert after.tao_rao == before.tao_rao
                assert passed.processed >= 2
                assert passed.execution_enabled is False
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_a_reduce_sells_alpha_worth_the_requested_tao(monkeypatch) -> None:
    tag = _tag()
    reduce_id = f"reduce-{tag}"
    price = 5_000_000
    held_alpha = 500 * TAO
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection, join_transaction_mode="create_savepoint")
                block, held, account, worker = _held_sell(
                    session, tag, reduce_id, requested=TAO, alpha=held_alpha, action="REDUCE"
                )
                worth = (TAO * TAO) // price
                settings = SimpleNamespace(paper=SimpleNamespace(follow=SimpleNamespace(max_lag_blocks=150)))
                plan = _quote_plan(session, session.get(PaperAccount, account.account_id), settings)
                assert [(item.lifecycle_id, item.direction, item.size_rao) for item in plan] == [
                    (held, "alpha_to_tao", worth)
                ]
                _store_plan(session, plan)
                before = snapshot(session, account.account_id)
                _enable(monkeypatch, worker, f"exit-reduce-{tag}")
                run_once(session, account.account_id, limit=10)
                after = snapshot(session, account.account_id)
                entry = session.scalar(
                    select(PaperEntry).where(
                        PaperEntry.account_id == account.account_id,
                        PaperEntry.kind == "sell",
                        PaperEntry.lifecycle_id == held,
                    )
                )
                assert entry is not None
                assert int(entry.alpha_rao) == worth
                assert worth * price // TAO == TAO
                assert after.alpha_rao[held] == before.alpha_rao[held] - worth
                assert after.alpha_rao[held] > 0
                assert after.tao_rao == before.tao_rao + TAO
                assert _attempt(session, reduce_id) == "approved"
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_an_open_exit_reservation_does_not_reduce_available_tao() -> None:
    tag = _tag()
    sell_id = f"sell-reserve-{tag}"
    buy_id = f"buy-reserve-{tag}"
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection, join_transaction_mode="create_savepoint")
                block, _held, account, _worker = _held_sell(session, tag, sell_id, requested=TAO, alpha=150 * TAO)
                sell = session.get(StrategySignal, sell_id)
                version = session.get(StrategyVersion, sell.version_id)
                _signal(session, version, _held, buy_id, "BUY", WHEN, block=block, price=5_000_000)
                session.add(
                    PaperReservation(
                        account_id=account.account_id,
                        signal_id=sell_id,
                        decision_id=f"exit-reserve-{tag}",
                        policy_version=f"exit-reserve-{tag}",
                        permitted_rao=150 * TAO,
                        expires_at=WHEN + timedelta(hours=1),
                    )
                )
                session.add(
                    PaperReservation(
                        account_id=account.account_id,
                        signal_id=buy_id,
                        decision_id=f"buy-reserve-{tag}",
                        policy_version=f"exit-reserve-{tag}",
                        permitted_rao=TAO,
                        expires_at=WHEN + timedelta(hours=1),
                    )
                )
                session.flush()
                view = snapshot(session, account.account_id)
                assert view.reserved_rao == TAO
                assert view.available_rao == view.tao_rao - TAO
                assert view.execution_enabled is False
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_quote_plan_returns_the_held_exit_quote() -> None:
    tag = _tag()
    sell_id = f"sell-plan-{tag}"
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection, join_transaction_mode="create_savepoint")
                block, held, account, _worker = _held_sell(session, tag, sell_id, requested=SELL, alpha=5_000)
                netuid = session.get(SubnetLifecycle, held).netuid
                settings = SimpleNamespace(paper=SimpleNamespace(follow=SimpleNamespace(max_lag_blocks=150)))
                plan = _quote_plan(session, session.get(PaperAccount, account.account_id), settings)
                assert [(item.lifecycle_id, item.netuid, item.block_number, item.direction, item.size_rao) for item in plan] == [
                    (held, netuid, block, "alpha_to_tao", 5_000)
                ]
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_a_recheck_skipped_exit_resolves_after_the_quote_hold_cap(monkeypatch) -> None:
    reset_quote_holds()
    tag = _tag()
    sell_id = f"sell-recheck-{tag}"
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection, join_transaction_mode="create_savepoint")
                block, _held, account, worker = _held_sell(session, tag, sell_id, requested=SELL, alpha=5_000)
                session.add(
                    PaperAttempt(
                        account_id=account.account_id,
                        signal_id=sell_id,
                        block_number=block,
                        reason="unvalidated",
                    )
                )
                session.flush()
                policy = _policy(worker, tag, 8)
                note_quote_hold(account.account_id, sell_id, block)
                held_back = recheck_unvalidated(
                    session,
                    account.account_id,
                    policy,
                    SELL,
                    watermark=block,
                    max_lag_blocks=150,
                    returns_for=lambda _session, _signal, _cache: (lambda: None),
                )
                assert held_back == 0
                assert _attempt(session, sell_id) == "unvalidated"
                while quote_hold_progress(account.account_id, sell_id, block)[0] < QUOTE_HOLD_PASSES:
                    note_quote_hold(account.account_id, sell_id, block)
                resolved = recheck_unvalidated(
                    session,
                    account.account_id,
                    policy,
                    SELL,
                    watermark=block,
                    max_lag_blocks=150,
                    returns_for=lambda _session, _signal, _cache: (lambda: None),
                )
                assert resolved == 1
                assert _attempt(session, sell_id) == "no_quote"
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_an_unquoteable_exit_does_not_stall_the_following_buy(monkeypatch) -> None:
    reset_quote_holds()
    tag = _tag()
    sell_id = f"a-sell-{tag}"
    buy_id = f"z-buy-{tag}"
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection, join_transaction_mode="create_savepoint")
                block, held, account, worker = _held_sell(session, tag, sell_id, requested=SELL, alpha=5_000)
                _buy_beside(session, sell_id, held, buy_id, block)
                _enable(monkeypatch, worker, f"exit-stall-{tag}")
                for _ in range(QUOTE_HOLD_PASSES):
                    run_once(session, account.account_id, limit=10)
                    assert _attempt(session, sell_id) is None
                    assert _attempt(session, buy_id) is None
                    assert worker.last_block == block - 1
                passed = run_once(session, account.account_id, limit=10)
                assert _attempt(session, sell_id) == "no_quote"
                assert _attempt(session, buy_id) is not None
                assert passed.processed >= 1
                assert passed.execution_enabled is False
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_the_exit_quote_hold_releases_as_no_quote(monkeypatch) -> None:
    reset_quote_holds()
    tag = _tag()
    sell_id = f"sell-cap-{tag}"
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection, join_transaction_mode="create_savepoint")
                block, _held, account, worker = _held_sell(session, tag, sell_id, requested=SELL, alpha=5_000)
                _enable(monkeypatch, worker, f"exit-cap-{tag}")
                for _ in range(QUOTE_HOLD_PASSES):
                    run_once(session, account.account_id, limit=10)
                    assert _attempt(session, sell_id) is None
                    assert worker.last_block == block - 1
                run_once(session, account.account_id, limit=10)
                assert _attempt(session, sell_id) == "no_quote"
                assert worker.execution_enabled is False
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_an_older_exit_does_not_block_the_pass(monkeypatch) -> None:
    reset_quote_holds()
    tag = _tag()
    sell_id = f"m-sell-{tag}"
    buy_id = f"z-buy-{tag}"
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection, join_transaction_mode="create_savepoint")
                block, held, account, worker = _held_sell(
                    session, tag, sell_id, requested=SELL, alpha=5_000, extra_block=-5
                )
                worker.last_block = block - 6
                worker.last_signal_id = ""
                newest = session.get(StrategySignal, sell_id)
                session.add(
                    LiquidityEstimate(
                        lifecycle_id=held,
                        block_number=int(newest.as_of_block),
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
                session.flush()
                _buy_beside(session, sell_id, held, buy_id, int(newest.as_of_block))
                _enable(monkeypatch, worker, f"exit-older-{tag}")
                passed = run_once(session, account.account_id, limit=10)
                assert _attempt(session, f"sell-old-{tag}") == "no_quote"
                assert _attempt(session, buy_id) is not None
                assert passed.processed >= 1
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def _buy_beside(session: Session, sell_id: str, lifecycle: int, buy_id: str, block: int) -> None:
    sell = session.get(StrategySignal, sell_id)
    version = session.get(StrategyVersion, sell.version_id)
    _signal(session, version, lifecycle, buy_id, "BUY", WHEN, block=block, price=5_000_000)
    validate_signal(session, buy_id, "Nathan", WHEN + timedelta(hours=2), WHEN)
    session.add(
        LiquidityEstimate(
            lifecycle_id=lifecycle,
            block_number=block,
            direction="tao_to_alpha",
            size_rao=SELL,
            model_version=MODEL_VERSION,
            quoted_at=WHEN,
            fee_rao=0,
            output_rao=1_000,
            slippage_rao=0,
            stale=False,
        )
    )
    session.flush()


def _attempt(session: Session, signal_id: str) -> str | None:
    row = session.scalar(select(PaperAttempt).where(PaperAttempt.signal_id == signal_id))
    return None if row is None else row.reason


def _held_sell(
    session: Session,
    tag: str,
    sell_id: str,
    *,
    requested: int,
    alpha: int,
    extra_block: int | None = None,
    action: str = "SELL",
):
    quote_max = session.scalar(select(LiquidityEstimate.block_number).order_by(LiquidityEstimate.block_number.desc()).limit(1))
    block = max(_free_block(session), int(quote_max or 0) + 500)
    ensure_block_span(session.connection(), block - 10, block + 1)
    held = _lifecycle(session)
    version = _version(session, f"exit-case-{tag}")
    approve_strategy(session, version.id, "Nathan", "opens the held subnet", WHEN)
    account = open_account(session, f"exit-case-{tag}", 100 * TAO, WHEN)
    authorize(session, "REALTIME_PAPER", account.account_id, f"exit-case-{tag}")
    worker = arm(session, account.account_id, requested, None, None, WHEN)
    worker.last_block = block - 1
    worker.last_signal_id = ""
    _open(session, account.account_id, version, held, f"open-case-{tag}", alpha=alpha)
    if extra_block is not None:
        older = f"sell-old-{tag}"
        _signal(session, version, held, older, "SELL", WHEN, block=block + extra_block, price=5_000_000)
        validate_signal(session, older, "Nathan", WHEN + timedelta(hours=2), WHEN)
    _signal(session, version, held, sell_id, action, WHEN, block=block, price=5_000_000)
    validate_signal(session, sell_id, "Nathan", WHEN + timedelta(hours=2), WHEN)
    _block(session, block)
    if extra_block is not None:
        _block(session, block + extra_block)
    _checkpoint(session, block)
    session.flush()
    return block, held, account, worker


def _enable_one_slot(monkeypatch, worker, version: str) -> None:
    monkeypatch.setattr(
        "app.paper.worker.PaperRiskLimits",
        lambda _positions, _scale, _version: PaperRiskLimits(1, False, version),
    )
    monkeypatch.setattr("app.paper.signal.signal_outside_universe", lambda *_args, **_kwargs: False)
    worker.risk_budget = Decimal("0.01")
    worker.stop_distance = Decimal("0.05")
    worker.enforce_reserve = False
    worker.require_expiry = True
    worker.require_quote = True
    worker.require_regime = False
    worker.require_correlation = False
    worker.require_volatility = False
    worker.require_drawdown = False


def _enable(monkeypatch, worker, version: str) -> None:
    monkeypatch.setattr(
        "app.paper.worker.PaperRiskLimits",
        lambda positions, scale, _version: PaperRiskLimits(positions, scale, version),
    )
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


def _store_plan(session: Session, plan) -> None:
    def fetch(requests):
        return {request: RuntimeQuote(TAO, 0, 0) for request in requests}

    def store(results) -> int:
        _store(session, results, WHEN)
        return sum(1 for quote in results.values() if quote is not None)

    fetch_then_store(plan, fetch, store)


def _block(session: Session, number: int) -> None:
    digest = uuid.uuid4().hex
    session.add(
        Block(
            block_number=number,
            block_hash=f"0x{digest}{number:032x}",
            parent_hash=f"0x{number:064x}",
            block_time=WHEN,
            spec_version=493,
            extrinsic_count=0,
            event_count=0,
            source="backfill",
        )
    )
    session.flush()
