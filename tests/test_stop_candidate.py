"""A foreign reversion stop is not the newest exit, so the opener's sell still fills."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics.liquidity import MODEL_VERSION
from app.database.models import Block, LiquidityEstimate
from app.database.models.btps import PaperAttempt
from app.database.models.btss import StrategyRun, StrategySignal, StrategyVersion
from app.database.partitions import ensure_block_span
from app.paper.account import open_account, snapshot
from app.paper.follow import oldest_untried_held_exit
from app.paper.policy import PaperRiskLimits
from app.paper.policy_validate import set_auto_validation, validate_held_exits
from app.paper.worker import arm, run_once
from app.strategy.validation import approve_strategy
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
                _book_exit(connection, session, reversion, sell_block)
                _quote(session, momentum_life, sell_block)
                _plain_block(session, stop_block)
                _plain_block(session, later_block)
                _checkpoint(session, head)
                session.flush()
                assert validate_held_exits(
                    session, account.account_id, WHEN + timedelta(hours=1), watermark=head, max_lag_blocks=150, limit=10,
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


def _plain_block(session: Session, block: int) -> None:
    session.add(
        Block(
            block_number=block, block_hash=f"0x{block:064x}", parent_hash=f"0x{(block - 1):064x}",
            block_time=WHEN, spec_version=493, extrinsic_count=0, event_count=0, source="backfill",
        )
    )
    session.flush()


def _still_the_exit(session: Session, real: dict, stops: dict) -> None:
    for signal in real.values():
        assert session.get(StrategySignal, signal.signal_id).validation_status == "VALIDATED"
        assert session.get(StrategySignal, signal.signal_id).execution_enabled is False
    for signal in stops.values():
        assert session.get(StrategySignal, signal.signal_id).validation_status == "UNVALIDATED"
