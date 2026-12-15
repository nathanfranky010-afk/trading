"""A revoked version does not publish BUY. A missing selection does not block one."""

from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.config.loader import project_root
from app.database.models import SubnetLifecycle
from app.database.models.btss import StrategyReview, StrategySelection, StrategySignal, StrategyVersion
from app.strategy.baselines import BuyAndHold
from app.strategy.configuration import insert_version
from app.strategy.contracts import MarketSnapshot, PortfolioSnapshot, StrategyContext, StrategyDecision, SubnetIdentity
from app.strategy.momentum import MomentumStrategy
from app.strategy.publish import _entry_allowed, _store_one, research_registry
from app.strategy.validation import approve_strategy, revoke_strategy

WHEN = datetime(2026, 12, 15, tzinfo=timezone.utc)


def _session():
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    return engine, connection, transaction, session


def _version_zero(session: Session, name: str, hypothesis: str) -> StrategyVersion:
    row = session.scalars(
        select(StrategyVersion).where(StrategyVersion.strategy_id == name, StrategyVersion.version == "0")
    ).first()
    if row is not None:
        return row
    return insert_version(
        session, name, {}, hypothesis=hypothesis, origin="HUMAN",
        saved_at=WHEN, parent_version_id=None, version_label="0",
    )


def _lifecycle(session: Session) -> SubnetLifecycle:
    netuid = int(session.scalar(select(func.coalesce(func.max(SubnetLifecycle.netuid), 0))) or 0) + 1
    row = SubnetLifecycle(
        netuid=netuid,
        registered_at_block=1,
        mechanism=1,
        market_kind="alpha_amm",
        first_seen_block=1,
    )
    session.add(row)
    session.flush()
    return row


def _context(lifecycle: SubnetLifecycle, config_hash: str, block: int) -> StrategyContext:
    identity = SubnetIdentity(
        lifecycle.id, lifecycle.netuid, 1, "alpha_amm", 1, None, "finney", 1, block, "h", WHEN, None, WHEN, "complete",
    )
    market = MarketSnapshot(lifecycle.id, block, "h", WHEN, None, WHEN, "pool", None, None, 1_000_000, None, "complete")
    return StrategyContext(
        identity, market, (), (), PortfolioSnapshot(False, False, None), block, WHEN, config_hash, "btss-publish-v5",
    )


def _decision(action: str) -> StrategyDecision:
    return StrategyDecision(action=action, reasons=(action.lower(),), factors=(), blocked_reason=None)


def test_no_selection_keeps_approved_buys_and_blocks_revoked_v22(monkeypatch) -> None:
    engine, connection, transaction, session = _session()
    try:
        lifecycle = _lifecycle(session)
        momentum = _version_zero(session, "momentum", "selected by its version 0 row")
        approve_strategy(session, momentum.id, "Nathan", "version 0 stays approved without a selection", WHEN)
        held = _version_zero(session, "buy_and_hold", "revoked book")
        approve_strategy(session, held.id, "Nathan", "opened the book", WHEN)
        revoke_strategy(session, held.id, "Nathan", "revoked Dec 7", WHEN + timedelta(minutes=1))
        session.flush()
        assert session.get(StrategySelection, "momentum") is None
        assert session.get(StrategySelection, "buy_and_hold") is None
        assert _entry_allowed(session, "momentum", "0", None, "BUY") is True
        assert _entry_allowed(session, "breakout", "0", None, "BUY") is True
        assert _entry_allowed(session, "buy_and_hold", "0", None, "BUY") is False
        assert _entry_allowed(session, "buy_and_hold", "0", None, "SELL") is True
        assert _entry_allowed(session, "buy_and_hold", "0", None, "REDUCE") is True
        assert _entry_allowed(session, "buy_and_hold", "0", held.id, "BUY") is False

        log = logging.getLogger("test")
        buy_hash = momentum.config_hash
        monkeypatch.setattr(
            "app.strategy.publish._evaluate_strategy",
            lambda *_args, **_kwargs: type("Signal", (), {"signal_id": f"mom-buy-{momentum.id}", "decision": _decision("BUY")})(),
        )
        stored, rejected = _store_one(
            session, research_registry(), MomentumStrategy(), {}, buy_hash,
            _context(lifecycle, buy_hash, 10), WHEN, None, 0, 0, log, None,
        )
        assert (stored, rejected) == (1, 0)
        bought = session.scalar(select(StrategySignal).where(StrategySignal.signal_id == f"mom-buy-{momentum.id}"))
        assert bought is not None and bought.action == "BUY" and bought.execution_enabled is False

        sell_hash = held.config_hash
        monkeypatch.setattr(
            "app.strategy.publish._evaluate_strategy",
            lambda *_args, **_kwargs: type("Signal", (), {"signal_id": f"bh-sell-{held.id}", "decision": _decision("SELL")})(),
        )
        stored, rejected = _store_one(
            session, research_registry(), BuyAndHold(), {}, sell_hash,
            _context(lifecycle, sell_hash, 11), WHEN, None, 0, 0, log, None,
        )
        assert (stored, rejected) == (1, 0)
        sell = session.scalar(select(StrategySignal).where(StrategySignal.signal_id == f"bh-sell-{held.id}"))
        assert sell is not None and sell.action == "SELL" and sell.version_id == held.id and sell.execution_enabled is False

        monkeypatch.setattr(
            "app.strategy.publish._evaluate_strategy",
            lambda *_args, **_kwargs: type("Signal", (), {"signal_id": f"bh-buy-{held.id}", "decision": _decision("BUY")})(),
        )
        stored, rejected = _store_one(
            session, research_registry(), BuyAndHold(), {}, sell_hash,
            _context(lifecycle, sell_hash, 12), WHEN, None, 0, 0, log, None,
        )
        assert (stored, rejected) == (0, 0)
        assert session.get(StrategySignal, f"bh-buy-{held.id}") is None
        assert session.scalar(
            select(StrategyReview).where(StrategyReview.version_id == held.id, StrategyReview.status == "REVOKED")
        ) is not None
    finally:
        transaction.rollback()
        connection.close()
        engine.dispose()
