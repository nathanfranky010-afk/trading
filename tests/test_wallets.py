"""Wallet and whale rows from captured events. The database case rolls back."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from isolation import hide_committed
from sqlalchemy.pool import NullPool

from app.config.loader import project_root
from app.config.settings import WhaleSettings
from app.database.models import (
    Block,
    BlockchainEvent,
    MarketTransaction,
    SubnetLifecycle,
    WalletBalanceSnapshot,
    WhaleEvent,
)
from app.processing.trades import classify_stake
from app.processing.wallets import (
    buy_hits,
    ownership_links,
    parse_transfer,
    record_transfer,
    record_watched_balance,
    record_whale,
    stake_move_hits,
    transfer_hits,
)

FIXTURES = project_root() / "tests" / "fixtures" / "chain" / "spec-491"
WHEN = datetime(2026, 11, 19, 14, 37, 12, tzinfo=timezone.utc)
BLOCK = 9_000_400
ONE_TAO = WhaleSettings(absolute_tao=Decimal("1"))
MOVE_TAO = WhaleSettings(absolute_tao=Decimal("0.0002"))


def _load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_large_buy_and_transfer_use_different_types() -> None:
    added = _load("stake_added.json")["sample"]
    buy = classify_stake("StakeAdded", added, market_kind="alpha_amm")
    assert buy is not None
    buy_types = {hit.event_type for hit in buy_hits(buy, ONE_TAO)}
    transfer = parse_transfer(_load("transfer.json")["sample"])
    transfer_types = {hit.event_type for hit in transfer_hits(transfer, ONE_TAO)}
    assert buy_types == {"large_buy"}
    assert transfer_types == {"large_transfer"}
    assert transfer.amount_rao == 3_989_600_000
    assert buy_hits(buy, WhaleSettings()) == []
    history = [1] * 30
    named = {hit.threshold_name for hit in buy_hits(buy, WhaleSettings(), history_tao_rao=history, price_impact=Decimal("0.02"))}
    assert named == {"percentile", "price_impact"}
    assert buy_hits(buy, WhaleSettings(), history_tao_rao=[1, 2], price_impact=Decimal("0.019")) == []


def test_same_subnet_move_is_not_a_trade_and_can_be_a_whale_transfer() -> None:
    moved = _load("stake_and_hotkey_transferred.json")["sample"]
    assert moved["origin_netuid"] == moved["destination_netuid"]
    assert classify_stake("StakeAndHotkeyTransferred", [], market_kind="alpha_amm") is None
    assert stake_move_hits(moved, ONE_TAO) == []
    hits = stake_move_hits(moved, MOVE_TAO)
    assert len(hits) == 1
    assert hits[0].event_type == "large_transfer"
    assert hits[0].reason == "same_subnet_stake_move"
    assert hits[0].value_tao_rao == 216626
    assert ownership_links([moved["origin_coldkey"], moved["destination_coldkey"]]) == []


def _database_url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    name = make_url(url).database
    if not name or not name.endswith("_test"):
        pytest.fail(f"database name must end with _test, got {name!r}")
    return url


def test_whale_rows_round_trip() -> None:
    url = _database_url()
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    added = _load("stake_added.json")["sample"]
    transfer = parse_transfer(_load("transfer.json")["sample"])
    moved = _load("stake_and_hotkey_transferred.json")["sample"]
    buy = classify_stake("StakeAdded", added, market_kind="alpha_amm")
    assert buy is not None
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            hide_committed(connection, analytics=True)
            session = Session(bind=connection)
            session.add(
                Block(
                    block_number=BLOCK,
                    block_hash=f"0x{BLOCK:064x}",
                    parent_hash="0x" + "22" * 32,
                    block_time=WHEN,
                    spec_version=491,
                    extrinsic_count=0,
                    event_count=3,
                    source="live",
                )
            )
            lifecycle = SubnetLifecycle(
                netuid=9,
                registered_at_block=1,
                mechanism=1,
                market_kind="alpha_amm",
                first_seen_block=BLOCK,
            )
            session.add(lifecycle)
            session.flush()
            session.add(
                BlockchainEvent(
                    block_number=BLOCK,
                    event_index=0,
                    phase="ApplyExtrinsic",
                    module="Balances",
                    event_name="Transfer",
                    attributes=_load("transfer.json")["sample"],
                    attribute_shape="named",
                )
            )
            session.add(
                BlockchainEvent(
                    block_number=BLOCK,
                    event_index=2,
                    phase="ApplyExtrinsic",
                    module="SubtensorModule",
                    event_name="StakeAndHotkeyTransferred",
                    attributes=moved,
                    attribute_shape="named",
                )
            )
            session.flush()
            record_transfer(session, block_number=BLOCK, event_index=0, transfer=transfer)
            for hit in buy_hits(buy, ONE_TAO):
                record_whale(
                    session,
                    hit,
                    block_number=BLOCK,
                    event_index=1,
                    event_time=WHEN,
                    lifecycle_id=lifecycle.id,
                )
            for hit in transfer_hits(transfer, ONE_TAO):
                record_whale(
                    session,
                    hit,
                    block_number=BLOCK,
                    event_index=0,
                    event_time=WHEN,
                    lifecycle_id=None,
                )
            for hit in stake_move_hits(moved, MOVE_TAO):
                record_whale(
                    session,
                    hit,
                    block_number=BLOCK,
                    event_index=2,
                    event_time=WHEN,
                    lifecycle_id=lifecycle.id,
                )
            types = set(session.scalars(select(WhaleEvent.event_type)).all())
            assert types == {"large_buy", "large_transfer"}
            reasons = set(session.scalars(select(WhaleEvent.reason)).all())
            assert "same_subnet_stake_move" in reasons
            assert "common_owner" not in reasons
            assert session.scalar(select(func.count()).select_from(MarketTransaction)) == 0
            watched = record_watched_balance(
                session,
                block_number=BLOCK,
                ss58=transfer.source,
                free_tao_rao=1_000_000_000,
                watched={transfer.source},
            )
            skipped = record_watched_balance(
                session,
                block_number=BLOCK,
                ss58=transfer.destination,
                free_tao_rao=1,
                watched={transfer.source},
            )
            assert watched is True
            assert skipped is False
            assert session.scalar(select(func.count()).select_from(WalletBalanceSnapshot)) == 1
            transaction.rollback()
    finally:
        engine.dispose()
