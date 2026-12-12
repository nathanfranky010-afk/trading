from dataclasses import replace
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import LiquidityEstimate, SubnetPoolSnapshot
from app.database.models.btps import PaperFill, PaperSnapshot
from app.database.models.btss import StrategySignal, StrategyVersion
from app.database.partitions import ensure_block_span
from app.paper.account import open_account, snapshot
from app.paper.signal import _peak_equity, propose
from app.strategy.validation import validate_signal
from tests.test_paper_exit_gates import _checkpoint, _engine, _signal
from tests.test_paper_risk_isolation import POLICY, RETURNS, _buy_signal
from tests.test_paper_recheck import SIZE, TAO, WHEN, _block


def test_peak_survives_restart_halts_buy_at_cap_but_allows_exit(monkeypatch):
    monkeypatch.setenv("BTIS_PAPER_MIN_HOLD_BLOCKS", "0")
    alpha = 10 * TAO
    policy = replace(POLICY, version="drawdown-test", max_drawdown_rao=10 * TAO)
    engine = _engine()
    try:
        with engine.connect() as conn, conn.begin() as tx:
            with Session(conn, join_transaction_mode="create_savepoint") as session:
                signal_id, block = _buy_signal(session)
                buy = session.get(StrategySignal, signal_id)
                version = session.get(StrategyVersion, buy.version_id)
                account = open_account(session, f"drawdown-{block}", 100 * TAO, WHEN).account_id
                # The first mark values the ten acquired alpha at 20 TAO;
                # at the next signal they are worth only 10 TAO.
                buy.reference_price_rao = 2 * TAO
                pool = session.get(SubnetPoolSnapshot, (block, buy.lifecycle_id))
                pool.spot_price_rao = 2 * TAO
                quote = session.scalars(select(LiquidityEstimate).where(
                    LiquidityEstimate.lifecycle_id == buy.lifecycle_id,
                    LiquidityEstimate.block_number == block,
                    LiquidityEstimate.direction == "tao_to_alpha",
                    LiquidityEstimate.size_rao == SIZE,
                )).one()
                quote.output_rao = alpha
                assert propose(session, policy, account, signal_id, WHEN, SIZE, RETURNS).reason == "approved"
                next_block = block + 1
                ensure_block_span(conn, next_block, next_block + 1)
                _block(session, next_block)
                _checkpoint(session, next_block)
                session.add(SubnetPoolSnapshot(lifecycle_id=buy.lifecycle_id, block_number=next_block,
                                               spot_price_rao=TAO, tao_reserve_rao=pool.tao_reserve_rao))
                session.add(LiquidityEstimate(lifecycle_id=buy.lifecycle_id, block_number=next_block,
                                              direction="tao_to_alpha", size_rao=SIZE, model_version="paper-v1",
                                              output_rao=alpha, slippage_rao=0, stale=False))
                for action in ("BUY", "SELL"):
                    signal = _signal(session, version, buy.lifecycle_id, f"dd-{action}-{block}", action, WHEN, next_block, TAO)
                    validate_signal(session, signal.signal_id, "operator", WHEN + timedelta(hours=1), WHEN)
                session.add(LiquidityEstimate(
                    lifecycle_id=buy.lifecycle_id, block_number=next_block, direction="alpha_to_tao",
                    size_rao=alpha, model_version="paper-v1", output_rao=9 * TAO, slippage_rao=0, stale=False,
                ))
                session.commit()

            with Session(conn, join_transaction_mode="create_savepoint") as restarted:
                refused = propose(restarted, policy, account, f"dd-BUY-{block}", WHEN, SIZE, RETURNS)
                assert refused.reason == "drawdown_halt"
                assert refused.reserved_rao == 0 and snapshot(restarted, account).tao_rao == 90 * TAO
                exit_order = propose(restarted, policy, account, f"dd-SELL-{block}", WHEN, alpha, RETURNS)
                assert exit_order.reason == "approved"
                assert snapshot(restarted, account).tao_rao == 99 * TAO
                assert not snapshot(restarted, account).alpha_rao
                marks = restarted.scalars(
                    select(PaperSnapshot).where(PaperSnapshot.account_id == account).order_by(PaperSnapshot.id)
                ).all()
                assert [m.equity_before_tao_rao for m in marks] == [100 * TAO, 100 * TAO, 100 * TAO]
                assert [m.equity_tao_rao for m in marks] == [110 * TAO, 100 * TAO, 99 * TAO]
                assert restarted.scalar(select(func.count(PaperFill.id)).where(
                    PaperFill.order_id.in_([m.order_id for m in marks])
                )) == 2
            tx.rollback()
    finally:
        engine.dispose()


def test_peak_includes_known_marks_only_from_this_account_block_and_time():
    engine = _engine()
    try:
        with engine.connect() as conn, conn.begin() as tx, Session(conn) as session:
            account = open_account(session, "peak-observations", 100, WHEN).account_id
            other = open_account(session, "other-peak-observations", 100, WHEN).account_id
            later = WHEN + timedelta(minutes=1)

            def mark(owner, block, moment, before, after):
                session.add(PaperSnapshot(
                    account_id=owner, block_number=block, as_of=moment,
                    equity_before_tao_rao=before, equity_tao_rao=after,
                    cash_tao_rao=0, reserved_rao=0, holdings_rao={}, realized_tao_rao=0,
                ))

            mark(account, 1, WHEN, None, 130)  # Closing mark from before the migration.
            mark(account, 2, WHEN, 150, 120)   # A fill reduced the equity seen by risk.
            mark(account, 2, WHEN, None, None)
            mark(account, 3, WHEN, 400, 410)
            mark(account, 2, later, 500, 510)
            mark(other, 1, WHEN, 600, 610)
            assert _peak_equity(session, account, 0, WHEN, 100, 90) == 100
            assert _peak_equity(session, account, 1, WHEN, 100, 90) == 130
            assert _peak_equity(session, account, 2, WHEN, 100, 90) == 150
            assert _peak_equity(session, account, 2, WHEN, 100, 160) == 160
            tx.rollback()
    finally:
        engine.dispose()
