"""A held validated SELL is quoted in alpha and then filled.

The chain client is replaced. The transaction rolls back. Ids and the policy
version are unique, and the database name must end in ``_test``.
"""

from __future__ import annotations

import uuid
from datetime import timedelta
from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics.liquidity import RuntimeQuote
from app.database.models import Block, LiquidityEstimate, SubnetLifecycle
from app.database.models.btps import PaperAccount
from app.database.partitions import ensure_block_span
from app.paper.account import open_account, snapshot
from app.paper.boundary import authorize
from app.paper.policy import PaperRiskLimits
from app.paper.quotes import fetch_then_store
from app.paper.worker import arm, run_once
from app.strategy.validation import approve_strategy, validate_signal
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
    _tag,
    _version,
)
from tests.test_paper_skip_held_exit import _assert_sell_fill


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
                    (held, netuid, block, "alpha_to_tao", SELL)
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
