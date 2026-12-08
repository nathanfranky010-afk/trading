"""A skip-ahead jump stops before an untried validated exit on a held lifecycle.

The transaction rolls back. Strategy, account, and signal ids are unique, and the
risk decision uses a private policy version, so a shared paper database is unchanged.
"""

from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Block, LiquidityEstimate
from app.database.models.btps import PaperAttempt, PaperEntry
from app.database.partitions import ensure_block_span
from app.paper.account import open_account, snapshot
from app.paper.follow import consider_follow_skip, note_skipped_unvalidated_buys, signal_is_stale
from app.paper.policy import PaperRiskLimits
from app.paper.worker import arm, run_once
from app.strategy.validation import approve_strategy, validate_signal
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

LAG = 150


def test_a_jump_stops_before_a_held_validated_sell_and_the_sell_is_attempted(monkeypatch) -> None:
    tag = _tag()
    sell_id = f"sell-anchor-{tag}"
    tried_buy = f"buy-tried-{tag}"
    waiting_buy = f"buy-waiting-{tag}"
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection, join_transaction_mode="create_savepoint")
                quote_max = session.scalar(select(LiquidityEstimate.block_number).order_by(LiquidityEstimate.block_number.desc()).limit(1))
                head = max(_free_block(session), int(quote_max or 0) + 500) + 100
                sell_block = head - 40
                waiting_block = head - 80
                ensure_block_span(connection, waiting_block - 1, head + 1)
                held = _lifecycle(session)
                other = _lifecycle(session)
                version = _version(session, f"skip-exit-{tag}")
                approve_strategy(session, version.id, "Nathan", "opens the held subnet", WHEN)
                account = open_account(session, f"skip-exit-{tag}", 100 * TAO, WHEN)
                worker = arm(session, account.account_id, SELL, None, None, WHEN)
                _open(session, account.account_id, version, held, f"open-skip-{tag}", alpha=5_000)
                _signal(session, version, held, sell_id, "SELL", WHEN, block=sell_block, price=5_000_000)
                _signal(session, version, other, tried_buy, "BUY", WHEN, block=head, price=5_000_000)
                _signal(session, version, other, waiting_buy, "BUY", WHEN, block=waiting_block, price=5_000_000)
                validate_signal(session, sell_id, "Nathan", WHEN + timedelta(hours=2), WHEN)
                validate_signal(session, tried_buy, "Nathan", WHEN + timedelta(hours=2), WHEN)
                session.add(
                    PaperAttempt(
                        account_id=account.account_id,
                        signal_id=tried_buy,
                        block_number=head,
                        reason="position_limit",
                    )
                )
                _book_exit(connection, session, held, sell_block)
                _quote_buy(session, other, head)
                _checkpoint(session, head)
                session.flush()
                noted = note_skipped_unvalidated_buys(
                    session, account.account_id, sell_block, "", head, LAG
                )
                assert noted == 1
                assert _reason(session, waiting_buy) == "unvalidated"
                worker.last_block = head - 400
                worker.last_signal_id = ""
                session.flush()
                moved = consider_follow_skip(session, worker, max_lag_blocks=LAG, skip_ahead=True, now=WHEN)
                assert moved is not None
                assert moved.reason == "validated_exit"
                assert worker.last_block == sell_block - 1
                assert worker.last_signal_id == ""
                assert signal_is_stale(worker.last_block, worker.last_signal_id, sell_block, sell_id) is False
                assert _reason(session, sell_id) is None
                before = snapshot(session, account.account_id)
                monkeypatch.setattr(
                    "app.paper.worker.PaperRiskLimits",
                    lambda positions, scale, _version: PaperRiskLimits(positions, scale, f"skip-exit-{tag}"),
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
                attempt = _reason(session, sell_id)
                assert attempt == "approved"
                assert passed.processed >= 1
                assert passed.execution_enabled is False
                _assert_sell_fill(session, account.account_id, held, before)
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def _quote_buy(session, lifecycle: int, block: int) -> None:
    digest = uuid.uuid4().hex
    if session.get(Block, block) is None:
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
            direction="tao_to_alpha",
            size_rao=SELL,
            model_version="paper-v1",
            output_rao=TAO,
            slippage_rao=0,
            stale=False,
        )
    )
    session.flush()


def _assert_sell_fill(session, account_id: int, lifecycle: int, before) -> None:
    after = snapshot(session, account_id)
    entry = session.scalar(
        select(PaperEntry).where(PaperEntry.account_id == account_id, PaperEntry.kind == "sell", PaperEntry.lifecycle_id == lifecycle)
    )
    assert entry is not None
    sold = before.alpha_rao[lifecycle]
    assert int(entry.alpha_rao) == sold
    assert lifecycle not in after.alpha_rao
    assert int(entry.tao_rao) == TAO
    assert after.tao_rao == before.tao_rao + TAO


def _reason(session, signal_id: str) -> str | None:
    row = session.scalar(select(PaperAttempt).where(PaperAttempt.signal_id == signal_id))
    return None if row is None else row.reason
