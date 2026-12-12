"""Two virtual accounts see the same signal, not the same risk decision."""

from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConfigError
from app.database.models.btps import PaperAttempt, PaperEntry, PaperFill, PaperOrder, PaperReservation
from app.database.models.btrs import RiskDecision
from app.database.partitions import ensure_block_span
from app.paper.account import deposit, open_account, snapshot
from app.paper.boundary import authorize
from app.paper.policy import PaperRiskLimits, stored_policy
from app.paper.signal import propose
from app.paper.worker import arm, run_once
from app.risk.decision import Policy
from app.risk.paper import PaperBook, paper
from app.strategy.validation import approve_strategy, validate_signal
from tests.test_paper_exit_gates import _checkpoint, _engine, _free_block, _signal, _version
from tests.test_paper_recheck import ALPHA, SIZE, TAO, WHEN, _block, _lifecycles, _market

pytestmark = pytest.mark.usefixtures("paper_fixture_clock")


POLICY = Policy(version="risk-isolation-test", risk_budget=Decimal("0.01"), stop_distance=Decimal("0.05"))
RETURNS = (Decimal("0.01"), Decimal("-0.01"))


@pytest.fixture
def connection():
    engine = _engine()
    try:
        with engine.connect() as conn:
            tx = conn.begin()
            try:
                yield conn
            finally:
                tx.rollback()
    finally:
        engine.dispose()


def _buy_signal(session):
    block = _free_block(session)
    ensure_block_span(session.connection(), block - 2, block + 1)
    for height in range(block - 2, block + 1):
        _block(session, height)
    session.flush()
    first, second = _lifecycles(session, block)
    _market(session, first, second, block)
    _checkpoint(session, block)
    version = _version(session, f"isolation-{block}", WHEN)
    signal = _signal(session, version, first.id, f"isolation-buy-{block}", "BUY", WHEN, block, price=5_000_000)
    approve_strategy(session, signal.version_id, "operator", "risk isolation fixture", WHEN)
    validate_signal(session, signal.signal_id, "operator", WHEN + timedelta(hours=1), WHEN)
    return signal.signal_id, block


@pytest.mark.parametrize("funded_first", [True, False], ids=["funded-first", "underfunded-first"])
def test_worker_decides_per_account_and_restart_does_not_repeat_an_order(connection, funded_first, monkeypatch):
    limits = PaperRiskLimits(policy_version=POLICY.version)
    monkeypatch.setattr("app.paper.worker.PaperRiskLimits", lambda *_: limits)
    with Session(connection, join_transaction_mode="create_savepoint") as session:
        signal_id, block = _buy_signal(session)
        funded = open_account(session, f"risk-funded-{block}", 100 * TAO, WHEN).account_id
        short = open_account(session, f"risk-short-{block}", TAO, WHEN).account_id
        accounts = (funded, short) if funded_first else (short, funded)
        for account_id in accounts:
            authorize(session, "REALTIME_PAPER", account_id, f"risk-run-{account_id}")
            worker = arm(session, account_id, SIZE, POLICY.risk_budget, POLICY.stop_distance, WHEN)
            worker.last_block = block - 1
            policy = stored_policy(worker, limits)
            assert run_once(session, account_id).processed == 1
        session.commit()

    with Session(connection, join_transaction_mode="create_savepoint") as restarted:
        attempts = dict(restarted.execute(
            select(PaperAttempt.account_id, PaperAttempt.decision_id).where(PaperAttempt.signal_id == signal_id)
        ).all())
        rows = restarted.scalars(select(RiskDecision).where(RiskDecision.signal_id == signal_id)).all()
        decisions = {row.decision_id: row for row in rows}
        assert decisions[attempts[funded]].reason == "approved"
        assert decisions[attempts[short]].reason == "insufficient_tao"
        assert decisions[attempts[funded]].paper_account_id == funded
        assert decisions[attempts[short]].paper_account_id == short
        assert attempts[funded] != attempts[short]
        assert len(decisions) == 2
        assert snapshot(restarted, funded).tao_rao == 90 * TAO
        assert snapshot(restarted, short).tao_rao == TAO
        # Now the short account could afford it; redelivery still uses its original verdict.
        deposit(restarted, short, "later-deposit", 100 * TAO)
        for account_id in accounts:
            assert run_once(restarted, account_id).processed == 0
            retry = propose(restarted, policy, account_id, signal_id, WHEN, SIZE, RETURNS, ignore_cursor_stale=True)
            assert retry.decision is not None and retry.decision.decision_id == attempts[account_id]
            assert retry.reason == decisions[attempts[account_id]].reason
            assert snapshot(restarted, account_id).reserved_rao == 0
        assert snapshot(restarted, funded).tao_rao == 90 * TAO
        assert snapshot(restarted, short).tao_rao == 101 * TAO
        assert restarted.scalars(select(PaperEntry.account_id).where(PaperEntry.ref.in_(attempts.values()))).all() == [funded]
        orders = restarted.scalars(select(PaperOrder).where(PaperOrder.signal_id == signal_id)).all()
        assert sorted((o.account_id, o.status) for o in orders) == sorted([(funded, "filled"), (short, "rejected")])
        fills = restarted.scalars(select(PaperFill).join(PaperOrder).where(PaperOrder.signal_id == signal_id)).all()
        assert [int(f.output_rao) for f in fills] == [ALPHA]
        reservations = restarted.scalars(select(PaperReservation).where(PaperReservation.signal_id == signal_id)).all()
        assert len(reservations) == 1
        assert reservations[0].account_id == funded and reservations[0].released_at is not None

        # Standalone risk batches have their own reservation pool under this same policy.
        book = PaperBook(WHEN, SIZE, 100 * TAO, SIZE, 0, 100 * TAO, RETURNS, holdings_rao={})
        standalone = paper(restarted, policy, signal_id, book)
        assert standalone.reason == "approved" and standalone.decision_id not in decisions


def test_pre_upgrade_fill_is_reused_only_by_its_own_account(connection, monkeypatch):
    with Session(connection, join_transaction_mode="create_savepoint") as session:
        signal_id, block = _buy_signal(session)
        owner = open_account(session, f"risk-legacy-{block}", 100 * TAO, WHEN).account_id
        other = open_account(session, f"risk-new-{block}", TAO, WHEN).account_id
        # Generate the old rows through the original, unscoped risk entry point.
        def unscoped(session, policy, signal_id, book, **_):
            return paper(session, policy, signal_id, book, adjust_cash=False)

        with monkeypatch.context() as old_code:
            old_code.setattr("app.paper.signal.paper", unscoped)
            original = propose(session, POLICY, owner, signal_id, WHEN, SIZE, RETURNS).decision
        assert original is not None and original.reason == "approved"
        session.commit()

    with Session(connection, join_transaction_mode="create_savepoint") as restarted:
        other_order = propose(restarted, POLICY, other, signal_id, WHEN, SIZE, RETURNS)
        assert other_order.reason == "insufficient_tao"
        retry = propose(restarted, POLICY, owner, signal_id, WHEN, SIZE, RETURNS)
        assert retry.decision == original
        assert snapshot(restarted, owner).tao_rao == 90 * TAO
        assert snapshot(restarted, other).reserved_rao == 0
        rows = restarted.scalars(select(RiskDecision).where(RiskDecision.signal_id == signal_id)).all()
        assert {row.paper_account_id for row in rows} == {None, other}
        owners = restarted.scalars(select(PaperOrder.account_id).where(PaperOrder.signal_id == signal_id)).all()
        assert sorted(owners) == sorted((owner, other))
        # An incomplete historical journal is not permission to execute a new order.
        restarted.delete(next(row for row in rows if row.decision_id == original.decision_id))
        restarted.flush()
        with pytest.raises(ConfigError, match="missing_risk_decision"):
            propose(restarted, POLICY, owner, signal_id, WHEN, SIZE, RETURNS)
        assert snapshot(restarted, owner).tao_rao == 90 * TAO
