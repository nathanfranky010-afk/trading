"""Paper walks a backlog instead of freezing, and the newest held exit still fills."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Block
from app.database.models.btps import PaperAttempt
from app.database.models.btss import StrategySignal
from app.database.partitions import ensure_block_span
from app.paper.account import open_account, snapshot
from app.paper.follow import consider_follow_skip
from app.paper.policy import PaperRiskLimits
from app.paper.policy_validate import set_auto_validation, validate_held_exits
from app.paper.worker import arm, catch_up, run_once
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


def test_a_backlog_is_walked_in_pages_until_the_watermark() -> None:
    tag = _tag()
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection, join_transaction_mode="create_savepoint")
                start = _free_block(session)
                ensure_block_span(connection, start, start + 6)
                for offset in range(5):
                    number = start + offset
                    session.add(Block(
                        block_number=number, block_hash=f"0x{number:064x}", parent_hash=f"0x{(number - 1):064x}",
                        block_time=WHEN, spec_version=493, extrinsic_count=0, event_count=0, source="backfill",
                    ))
                lifecycle = _lifecycle(session)
                version = _version(session, f"backlog-{tag}")
                account = open_account(session, f"backlog-{tag}", 100 * TAO, WHEN)
                worker = arm(session, account.account_id, TAO, None, None, WHEN)
                worker.last_block = start - 1
                worker.last_signal_id = ""
                for offset in range(5):
                    _signal(
                        session, version, lifecycle, f"backlog-{tag}-{offset}", "BUY", WHEN, block=start + offset,
                    )
                _checkpoint(session, start + 4)
                session.flush()
                passed = catch_up(session, account.account_id, page=2, max_pages=5)
                assert passed.processed == 5
                assert passed.last_block == start + 4
                assert len(session.scalars(select(PaperAttempt).where(PaperAttempt.account_id == account.account_id)).all()) == 5
                assert passed.execution_enabled is False
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_a_new_exit_arrives_each_bar_while_paper_is_behind() -> None:
    tag = _tag()
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection, join_transaction_mode="create_savepoint")
                start = _free_block(session)
                ensure_block_span(connection, start, start + 6)
                for offset in range(5):
                    number = start + offset
                    session.add(Block(
                        block_number=number, block_hash=f"0x{number:064x}", parent_hash=f"0x{(number - 1):064x}",
                        block_time=WHEN, spec_version=493, extrinsic_count=0, event_count=0, source="backfill",
                    ))
                lifecycle = _lifecycle(session)
                version = _version(session, f"arriving-{tag}")
                account = open_account(session, f"arriving-{tag}", 100 * TAO, WHEN)
                worker = arm(session, account.account_id, TAO, None, None, WHEN)
                worker.last_block = start - 1
                worker.last_signal_id = ""
                first = f"arriving-{tag}-0"
                _signal(session, version, lifecycle, first, "SELL", WHEN, block=start)
                _checkpoint(session, start + 4)
                session.flush()
                arrived = [first]

                def after_page(active, _passed) -> None:
                    if len(arrived) >= 5:
                        return
                    offset = len(arrived)
                    signal_id = f"arriving-{tag}-{offset}"
                    _signal(active, version, lifecycle, signal_id, "SELL", WHEN, block=start + offset)
                    arrived.append(signal_id)
                    active.flush()

                passed = catch_up(session, account.account_id, page=1, max_pages=8, after_page=after_page)
                attempts = session.scalars(
                    select(PaperAttempt.signal_id).where(PaperAttempt.account_id == account.account_id)
                ).all()
                assert arrived == [f"arriving-{tag}-{offset}" for offset in range(5)]
                assert set(attempts) == set(arrived)
                assert passed.processed == 5
                assert passed.last_block == start + 4
                assert passed.execution_enabled is False
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_each_catch_up_page_commits_on_its_own(monkeypatch) -> None:
    from app.paper.worker import WorkerPass
    from app.workers.paper import _running_pass

    calls = []

    def transact(_engine, operation):
        calls.append(operation)
        processed = 1 if len(calls) < 3 else 0
        return WorkerPass("running", processed, None, len(calls), "s", False)

    monkeypatch.setattr("app.workers.paper.paper_transaction", transact)
    _running_pass(object(), 1, object(), 10)
    assert len(calls) == 3
    assert calls[0].__defaults__ == (True,)
    assert calls[1].__defaults__ == (False,)
    assert calls[2].__defaults__ == (False,)


def test_older_exits_are_superseded_and_the_newest_still_fills(monkeypatch) -> None:
    tag = _tag()
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection, join_transaction_mode="create_savepoint")
                head = _free_block(session) + 80
                older = head - 30
                middle = head - 20
                newest = head - 10
                ensure_block_span(connection, older - 1, head + 1)
                lifecycle = _lifecycle(session)
                version = _version(session, f"supersede-{tag}")
                approve_strategy(session, version.id, "Nathan", "opens the held subnet", WHEN)
                account = open_account(session, f"supersede-{tag}", 100 * TAO, WHEN)
                worker = arm(session, account.account_id, SELL, None, None, WHEN)
                set_auto_validation(session, account.account_id, True, 4, 10, WHEN)
                _open(session, account.account_id, version, lifecycle, f"open-{tag}")
                ids = []
                for block, name in ((older, "old"), (middle, "mid"), (newest, "new")):
                    signal_id = f"sell-{name}-{tag}"
                    ids.append(signal_id)
                    _signal(
                        session, version, lifecycle, signal_id, "SELL",
                        WHEN + timedelta(minutes=2), block=block, price=5_000_000,
                    )
                _book_exit(connection, session, lifecycle, newest)
                _checkpoint(session, head)
                session.flush()
                assert validate_held_exits(
                    session, account.account_id, WHEN + timedelta(hours=1), watermark=head, max_lag_blocks=150, limit=10,
                ) == 1
                statuses = dict(session.execute(select(StrategySignal.signal_id, StrategySignal.validation_status).where(StrategySignal.signal_id.in_(ids))).all())
                assert statuses[ids[0]] == "EXPIRED"
                assert statuses[ids[1]] == "EXPIRED"
                assert statuses[ids[2]] == "VALIDATED"
                worker.last_block = head - 400
                worker.last_signal_id = ""
                moved = consider_follow_skip(session, worker, max_lag_blocks=150, skip_ahead=True, now=WHEN)
                assert moved is not None
                assert worker.last_block == newest - 1
                monkeypatch.setattr(
                    "app.paper.worker.PaperRiskLimits",
                    lambda positions, scale, _version: PaperRiskLimits(positions, scale, f"supersede-{tag}"),
                )
                for name in (
                    "enforce_reserve", "require_expiry", "require_quote", "require_regime",
                    "require_correlation", "require_volatility", "require_drawdown",
                ):
                    setattr(worker, name, True)
                before = snapshot(session, account.account_id)
                passed = run_once(session, account.account_id, limit=10)
                assert passed.processed >= 1
                assert passed.execution_enabled is False
                attempt = session.scalar(select(PaperAttempt.reason).where(PaperAttempt.signal_id == ids[2]))
                assert attempt == "approved"
                _assert_sell_fill(session, account.account_id, lifecycle, before)
            finally:
                transaction.rollback()
    finally:
        engine.dispose()
