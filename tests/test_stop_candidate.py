"""A foreign reversion stop is not the newest exit, so the opener's sell still fills."""

from __future__ import annotations

from datetime import timedelta
from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics.liquidity import MODEL_VERSION
from app.database.models import Block, LiquidityEstimate
from app.database.models.btps import PaperAccount, PaperAttempt
from app.database.models.btss import StrategyRun, StrategySignal, StrategyVersion
from app.database.partitions import ensure_block_span
from app.paper.account import open_account, snapshot
from app.paper.boundary import authorize
from app.paper.churn import min_hold_blocks
from app.paper.follow import oldest_untried_held_exit
from app.paper.policy import PaperRiskLimits, stored_policy
from app.paper.policy_validate import set_auto_validation, validate_held_exits
from app.paper.quotes import held_exits_to_quote
from app.paper.recheck import recheck_unvalidated
from app.paper.worker import arm, returns_provider, run_once
from app.strategy.validation import approve_strategy, validate_signal
from app.workers.paper import _quote_plan
from tests.test_paper_exit_gates import (
    SELL,
    TAO,
    WHEN,
    _book_exit,
    _checkpoint,
    _engine,
    _free_block,
    _lifecycle,
    _open,
    _signal,
    _tag,
    _version,
)
from tests.test_paper_skip_held_exit import _assert_sell_fill


def test_a_foreign_stop_does_not_supersede_the_opener_sell(monkeypatch) -> None:
    tag = _tag()
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection, join_transaction_mode="create_savepoint")
                head = _free_block(session) + 80
                sell_block = head - 20
                stop_block = head - 10
                later_block = head - 5
                ensure_block_span(connection, sell_block - 1, head + 1)
                reversion = _lifecycle(session)
                momentum_life = _lifecycle(session)
                parent = _version(session, f"mean-reversion-{tag}")
                challenger = _child(session, parent, f"1202-{tag}")
                momentum = _version(session, f"momentum-{tag}")
                for version, evidence in (
                    (parent, "v27 opens"),
                    (challenger, "v1202 stop"),
                    (momentum, "momentum opens"),
                ):
                    approve_strategy(session, version.id, "Nathan", evidence, WHEN)
                account = open_account(session, f"stop-candidate-{tag}", 100 * TAO, WHEN)
                worker = arm(session, account.account_id, SELL, None, None, WHEN)
                set_auto_validation(session, account.account_id, True, 4, 10, WHEN)
                _open(session, account.account_id, parent, reversion, f"open-v27-{tag}")
                _open(session, account.account_id, momentum, momentum_life, f"open-momentum-{tag}")
                moment = WHEN + timedelta(minutes=2)
                monkeypatch.setattr("app.paper.pricing.utc_now", lambda: moment + timedelta(seconds=1))
                real = {
                    reversion: _exit(session, parent, reversion, f"sell-v27-{tag}", sell_block, moment, "reversion_exit"),
                    momentum_life: _exit(session, momentum, momentum_life, f"sell-momentum-{tag}", sell_block, moment, "distribution"),
                }
                stops = {
                    reversion: _exit(session, challenger, reversion, f"stop-v27-{tag}", stop_block, moment, "reversion_stop"),
                    momentum_life: _exit(
                        session, challenger, momentum_life, f"stop-momentum-{tag}", stop_block, moment, "reversion_stop"
                    ),
                }
                _plain_block(session, sell_block, moment)
                _plain_block(session, stop_block)
                _plain_block(session, later_block)
                _checkpoint(session, head)
                session.flush()
                assert validate_held_exits(
                    session, account.account_id, moment, watermark=head, max_lag_blocks=150, limit=10,
                ) == 2
                _still_the_exit(session, real, stops)
                later = {
                    reversion: _exit(
                        session, challenger, reversion, f"stop-v27-later-{tag}", later_block,
                        WHEN + timedelta(minutes=3), "reversion_stop",
                    ),
                    momentum_life: _exit(
                        session, challenger, momentum_life, f"stop-momentum-later-{tag}", later_block,
                        WHEN + timedelta(minutes=3), "reversion_stop",
                    ),
                }
                assert validate_held_exits(
                    session, account.account_id, WHEN + timedelta(hours=2), watermark=head, max_lag_blocks=150, limit=10,
                ) == 0
                _still_the_exit(session, real, {**stops, **later})
                authorize(session, "REALTIME_PAPER", account.account_id, f"stop-candidate-{tag}")
                planned = held_exits_to_quote(session, account.account_id, head, 150)
                assert {row.signal_id for row in planned} == {signal.signal_id for signal in real.values()}
                settings = SimpleNamespace(
                    paper=SimpleNamespace(
                        follow=SimpleNamespace(max_lag_blocks=150),
                        risk=SimpleNamespace(max_open_positions=8, allow_scale_in=False, policy_version="stop-candidate"),
                    )
                )
                account_row = session.get(PaperAccount, account.account_id)
                plan = _quote_plan(session, account_row, settings)
                assert {(item.lifecycle_id, item.block_number, item.direction) for item in plan} == {
                    (reversion, sell_block, "alpha_to_tao"),
                    (momentum_life, sell_block, "alpha_to_tao"),
                }
                _quote(session, reversion, sell_block)
                _quote(session, momentum_life, sell_block)
                account_row.mode = None
                account_row.run_id = None
                anchor = oldest_untried_held_exit(session, account.account_id, head, 150)
                assert anchor is not None
                assert anchor[1] in {signal.signal_id for signal in real.values()}
                worker.last_block = sell_block - 1
                worker.last_signal_id = ""
                monkeypatch.setattr(
                    "app.paper.worker.PaperRiskLimits",
                    lambda positions, scale, _version: PaperRiskLimits(positions, scale, f"stop-candidate-{tag}"),
                )
                for name in (
                    "enforce_reserve", "require_expiry", "require_quote", "require_regime",
                    "require_correlation", "require_volatility", "require_drawdown",
                ):
                    setattr(worker, name, True)
                before = snapshot(session, account.account_id)
                passed = run_once(session, account.account_id, limit=10)
                assert passed.processed >= 2
                assert passed.execution_enabled is False
                for signal in real.values():
                    assert session.scalar(select(PaperAttempt.reason).where(PaperAttempt.signal_id == signal.signal_id)) == "approved"
                after_first = snapshot(session, account.account_id)
                assert int(after_first.tao_rao) == int(before.tao_rao) + 2 * TAO
                assert reversion not in after_first.alpha_rao
                assert momentum_life not in after_first.alpha_rao
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_the_challenger_stop_closes_the_position_it_opened(monkeypatch) -> None:
    tag = _tag()
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection, join_transaction_mode="create_savepoint")
                head = _free_block(session) + 40
                stop_block = head - 10
                ensure_block_span(connection, stop_block - 1, head + 1)
                lifecycle = _lifecycle(session)
                parent = _version(session, f"mean-parent-{tag}")
                challenger = _child(session, parent, f"1202-open-{tag}")
                approve_strategy(session, challenger.id, "Nathan", "v1202 opens and stops", WHEN)
                account = open_account(session, f"stop-own-{tag}", 100 * TAO, WHEN)
                worker = arm(session, account.account_id, SELL, None, None, WHEN)
                set_auto_validation(session, account.account_id, True, 4, 10, WHEN)
                _open(session, account.account_id, challenger, lifecycle, f"open-1202-{tag}")
                stop = _exit(
                    session, challenger, lifecycle, f"own-stop-{tag}", stop_block,
                    WHEN + timedelta(minutes=2), "reversion_stop",
                )
                _book_exit(connection, session, lifecycle, stop_block)
                _checkpoint(session, head)
                session.flush()
                assert validate_held_exits(
                    session, account.account_id, WHEN + timedelta(hours=1), watermark=head, max_lag_blocks=150, limit=10,
                ) == 1
                assert session.get(StrategySignal, stop.signal_id).validation_status == "VALIDATED"
                anchor = oldest_untried_held_exit(session, account.account_id, head, 150)
                assert anchor == (stop_block, stop.signal_id)
                worker.last_block = stop_block - 1
                worker.last_signal_id = ""
                monkeypatch.setattr(
                    "app.paper.worker.PaperRiskLimits",
                    lambda positions, scale, _version: PaperRiskLimits(positions, scale, f"stop-own-{tag}"),
                )
                for name in (
                    "enforce_reserve", "require_expiry", "require_quote", "require_regime",
                    "require_correlation", "require_volatility", "require_drawdown",
                ):
                    setattr(worker, name, True)
                before = snapshot(session, account.account_id)
                passed = run_once(session, account.account_id, limit=5)
                assert passed.processed >= 1
                assert passed.execution_enabled is False
                assert session.scalar(select(PaperAttempt.reason).where(PaperAttempt.signal_id == stop.signal_id)) == "approved"
                _assert_sell_fill(session, account.account_id, lifecycle, before)
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_a_min_hold_sell_survives_later_stops_and_fills_when_the_hold_ends(monkeypatch) -> None:
    tag = _tag()
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection, join_transaction_mode="create_savepoint")
                open_block = _free_block(session) + 40
                sell_block = open_block + 5
                hold_end = open_block + min_hold_blocks()
                ensure_block_span(connection, open_block - 1, hold_end + 5)
                lifecycle = _lifecycle(session)
                parent = _version(session, f"mean-hold-{tag}")
                challenger = _child(session, parent, f"1202-hold-{tag}")
                approve_strategy(session, parent.id, "Nathan", "v27 opens", WHEN)
                approve_strategy(session, challenger.id, "Nathan", "v1202 stop", WHEN)
                account = open_account(session, f"stop-hold-{tag}", 100 * TAO, WHEN)
                worker = arm(session, account.account_id, SELL, None, None, WHEN)
                open_id = f"open-hold-{tag}"
                _open(session, account.account_id, parent, lifecycle, open_id, alpha=5_000)
                session.get(StrategySignal, open_id).as_of_block = open_block
                sell = _exit(
                    session, parent, lifecycle, f"sell-hold-{tag}", sell_block, WHEN + timedelta(minutes=2), "reversion_exit",
                )
                validate_signal(session, sell.signal_id, "Nathan", WHEN + timedelta(hours=2), WHEN)
                _plain_block(session, sell_block)
                _checkpoint(session, sell_block)
                monkeypatch.setattr(
                    "app.paper.worker.PaperRiskLimits",
                    lambda positions, scale, _version: PaperRiskLimits(positions, scale, f"stop-hold-{tag}"),
                )
                for name in (
                    "enforce_reserve", "require_expiry", "require_quote", "require_regime",
                    "require_correlation", "require_volatility", "require_drawdown",
                ):
                    setattr(worker, name, True)
                worker.last_block = sell_block - 1
                worker.last_signal_id = ""
                run_once(session, account.account_id, limit=5)
                assert session.scalar(select(PaperAttempt.reason).where(PaperAttempt.signal_id == sell.signal_id)) == "min_hold"
                stops = []
                for step in range(1, 4):
                    block = sell_block + step
                    _plain_block(session, block)
                    stops.append(
                        _exit(
                            session, challenger, lifecycle, f"stop-hold-{step}-{tag}", block,
                            WHEN + timedelta(minutes=2 + step), "reversion_stop",
                        )
                    )
                _checkpoint(session, sell_block + 3)
                policy = stored_policy(worker, PaperRiskLimits(8, False, f"stop-hold-{tag}"))
                recheck_unvalidated(
                    session, account.account_id, policy, SELL,
                    watermark=sell_block + 3, max_lag_blocks=150, returns_for=returns_provider,
                )
                assert session.get(StrategySignal, sell.signal_id).validation_status == "VALIDATED"
                assert session.scalar(select(PaperAttempt.reason).where(PaperAttempt.signal_id == sell.signal_id)) == "min_hold"
                for stop in stops:
                    assert session.get(StrategySignal, stop.signal_id).validation_status != "EXPIRED"
                monkeypatch.setenv("BTIS_PAPER_MIN_HOLD_BLOCKS", "1")
                _quote(session, lifecycle, sell_block)
                _checkpoint(session, hold_end)
                recheck_unvalidated(
                    session, account.account_id, policy, SELL,
                    watermark=hold_end, max_lag_blocks=hold_end, returns_for=returns_provider,
                )
                assert session.scalar(select(PaperAttempt.reason).where(PaperAttempt.signal_id == sell.signal_id)) == "approved"
                assert lifecycle not in snapshot(session, account.account_id).alpha_rao
                assert sell.execution_enabled is False
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def _child(session: Session, parent: StrategyVersion, label: str) -> StrategyVersion:
    row = StrategyVersion(
        strategy_id=parent.strategy_id, version=label, code_hash=label, config_hash=label, created_at=WHEN,
        parent_version_id=parent.id,
    )
    session.add(row)
    session.flush()
    session.add(StrategyRun(version_id=row.id, evaluated_at=WHEN, status="completed"))
    session.flush()
    return row


def _exit(session, version, lifecycle, signal_id, block, moment, reason):
    signal = _signal(session, version, lifecycle, signal_id, "SELL", moment, block=block, price=5_000_000)
    signal.reasons = [reason]
    session.flush()
    return signal


def _quote(session: Session, lifecycle: int, block: int) -> None:
    session.add(
        LiquidityEstimate(
            lifecycle_id=lifecycle, block_number=block, direction="alpha_to_tao", size_rao=5_000,
            model_version=MODEL_VERSION, quoted_at=WHEN, fee_rao=0, output_rao=TAO, slippage_rao=0, stale=False,
        )
    )
    session.flush()


def _plain_block(session: Session, block: int, moment=WHEN) -> None:
    session.add(
        Block(
            block_number=block, block_hash=f"0x{block:064x}", parent_hash=f"0x{(block - 1):064x}",
            block_time=moment, spec_version=493, extrinsic_count=0, event_count=0, source="backfill",
        )
    )
    session.flush()


def _still_the_exit(session: Session, real: dict, stops: dict) -> None:
    for signal in real.values():
        assert session.get(StrategySignal, signal.signal_id).validation_status == "VALIDATED"
        assert session.get(StrategySignal, signal.signal_id).execution_enabled is False
    for signal in stops.values():
        assert session.get(StrategySignal, signal.signal_id).validation_status == "UNVALIDATED"
