"""Spec 491 market classification. The database case rolls back."""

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
from app.database.models import (
    Block,
    BlockchainEvent,
    DataQualityIssue,
    MarketCandle,
    MarketTransaction,
    SubnetEmission,
    SubnetLifecycle,
)
from app.processing.apply import apply_candles, apply_emissions, apply_stake_event
from app.processing.candles import execution_candle, spot_candle
from app.processing.emissions import copy_emissions
from app.processing.trades import FORMULA_VERSION, FeeMismatch, classify_stake

FIXTURES = project_root() / "tests" / "fixtures" / "chain" / "spec-491"
WHEN = datetime(2026, 11, 19, 14, 37, 12, tzinfo=timezone.utc)
BLOCK = 9_000_300
SPOT = 5_941_902


def _load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_buy_and_sell_match_the_captured_integers() -> None:
    added = _load("stake_added.json")["sample"]
    buy = classify_stake("StakeAdded", added, market_kind="alpha_amm")
    assert buy is not None
    assert buy.tx_type == "alpha_buy"
    assert buy.formula_version == FORMULA_VERSION
    assert buy.tao_rao == 3_989_600_000
    assert buy.alpha_rao == 64_975_546_444
    assert buy.fee_rao == 2_008_953
    assert buy.tao_gross_rao == 3_989_600_000
    assert buy.tao_net_rao == 3_989_600_000 - 2_008_953
    assert buy.alpha_gross_rao == 64_975_546_444
    assert buy.fee_asset == "TAO"
    assert buy.execution_price_rao == (buy.tao_net_rao * 1_000_000_000) // buy.alpha_gross_rao
    assert buy.execution_price_rao != SPOT

    removed = _load("stake_removed.json")["sample"]
    sell = classify_stake("StakeRemoved", removed, market_kind="alpha_amm")
    assert sell is not None
    assert sell.tx_type == "alpha_sell"
    assert sell.tao_rao == 7_838_895
    assert sell.alpha_rao == 1_214_498_135
    assert sell.fee_rao == 611_865
    assert sell.alpha_gross_rao == 1_214_498_135 + 611_865
    assert sell.tao_gross_rao == 7_838_895
    assert sell.fee_asset == "ALPHA"
    assert sell.execution_price_rao == (sell.tao_gross_rao * 1_000_000_000) // sell.alpha_gross_rao


def test_fee_mismatch_is_quarantined_and_a_reserve_change_is_not_volume() -> None:
    added = list(_load("stake_added.json")["sample"])
    added[5] = added[5] + 1
    with pytest.raises(FeeMismatch):
        classify_stake("StakeAdded", added, market_kind="alpha_amm")
    spot = spot_candle([SPOT, SPOT + 10])
    executed = execution_candle([])
    assert spot.close_price_rao == SPOT + 10
    assert executed.close_price_rao is None
    assert executed.buy_tao_rao is None
    assert executed.vwap_numerator_rao is None
    assert executed.vwap_denominator_rao is None
    assert spot.close_price_rao != (executed.close_price_rao or -1)


def test_transfer_and_hotkey_move_are_not_execution_volume() -> None:
    moved = _load("stake_and_hotkey_transferred.json")["sample"]
    assert classify_stake("StakeAndHotkeyTransferred", [], market_kind="alpha_amm") is None
    removed = [
        moved["origin_coldkey"],
        moved["origin_hotkey"],
        moved["amount"],
        0,
        moved["origin_netuid"],
        0,
    ]
    trade = classify_stake(
        "StakeRemoved",
        removed,
        market_kind="alpha_amm",
        companion_events={"StakeAndHotkeyTransferred"},
    )
    assert trade is not None
    assert trade.tx_type == "stake_transfer"
    assert trade.fee_asset is None
    assert execution_candle([trade]).vwap_numerator_rao is None


def test_emissions_copy_ignores_the_hardcoded_emission_field() -> None:
    info = _load("dynamic_1.json")
    copied = copy_emissions(info)
    assert copied.tao_in_emission_rao == 63188
    assert copied.alpha_in_emission_rao == 10634350
    assert copied.alpha_out_emission_rao == 1000000000
    assert info["emission"] == 0
    assert copied.tao_in_emission_rao != info["emission"]


def _database_url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    name = make_url(url).database
    if not name or not name.endswith("_test"):
        pytest.fail(f"database name must end with _test, got {name!r}")
    return url


def test_classified_rows_round_trip() -> None:
    url = _database_url()
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    added = _load("stake_added.json")["sample"]
    broken = list(added)
    broken[5] = broken[5] + 1
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            hide_committed(connection, analytics=True)
            session = Session(bind=connection)
            session.add(
                Block(
                    block_number=BLOCK,
                    block_hash=f"0x{BLOCK:064x}",
                    parent_hash="0x" + "11" * 32,
                    block_time=WHEN,
                    spec_version=491,
                    extrinsic_count=0,
                    event_count=2,
                    source="live",
                )
            )
            lifecycle = session.scalars(
                select(SubnetLifecycle).where(
                    SubnetLifecycle.netuid == 64,
                    SubnetLifecycle.registered_at_block == 1,
                )
            ).one_or_none()
            if lifecycle is None:
                lifecycle = SubnetLifecycle(
                    netuid=64,
                    registered_at_block=1,
                    mechanism=1,
                    market_kind="alpha_amm",
                    first_seen_block=BLOCK,
                )
                session.add(lifecycle)
                session.flush()
            for index, attributes in ((0, added), (1, broken)):
                session.add(
                    BlockchainEvent(
                        block_number=BLOCK,
                        event_index=index,
                        phase="ApplyExtrinsic",
                        module="SubtensorModule",
                        event_name="StakeAdded",
                        attributes=list(attributes),
                        attribute_shape="tuple",
                    )
                )
            session.flush()
            buy = apply_stake_event(
                session,
                block_number=BLOCK,
                event_index=0,
                lifecycle_id=lifecycle.id,
                event_name="StakeAdded",
                attributes=added,
                market_kind="alpha_amm",
                spot_price_rao=SPOT,
            )
            missed = apply_stake_event(
                session,
                block_number=BLOCK,
                event_index=1,
                lifecycle_id=lifecycle.id,
                event_name="StakeAdded",
                attributes=broken,
                market_kind="alpha_amm",
            )
            assert missed is None
            assert session.scalar(select(func.count()).select_from(MarketTransaction)) == 1
            stored = session.scalars(select(MarketTransaction)).one()
            assert int(stored.tao_gross_rao) == 3_989_600_000
            assert int(stored.alpha_gross_rao) == 64_975_546_444
            assert int(stored.fee_rao) == 2_008_953
            assert stored.formula_version == FORMULA_VERSION
            issue = session.scalars(select(DataQualityIssue)).one()
            assert issue.issue_code == "fee_identity"
            assert issue.status == "quarantined"
            raw = session.get(BlockchainEvent, (BLOCK, 1))
            assert raw.attributes[5] == broken[5]

            spot, executed = apply_candles(
                session,
                lifecycle_id=lifecycle.id,
                when=WHEN,
                interval="1m",
                spot_prices=[SPOT],
                trades=[buy],
            )
            assert spot.close_price_rao == SPOT
            assert executed.close_price_rao == buy.execution_price_rao
            assert executed.close_price_rao != spot.close_price_rao
            assert executed.vwap_numerator_rao == buy.tao_net_rao
            assert executed.vwap_denominator_rao == buy.alpha_gross_rao
            empty_spot, empty_executed = apply_candles(
                session,
                lifecycle_id=lifecycle.id,
                when=WHEN.replace(minute=38),
                interval="1m",
                spot_prices=[SPOT, SPOT + 1],
                trades=[],
            )
            assert empty_spot.close_price_rao == SPOT + 1
            assert empty_executed.vwap_numerator_rao is None
            assert empty_executed.buy_tao_rao is None
            rows = session.scalars(select(MarketCandle).where(MarketCandle.bucket_start != WHEN.replace(second=0, microsecond=0))).all()
            assert any(row.candle_basis == "executed_trade" and row.vwap_numerator_rao is None for row in rows)

            copied = copy_emissions(_load("dynamic_1.json"))
            apply_emissions(
                session,
                block_number=BLOCK,
                lifecycle_id=lifecycle.id,
                copied=copied,
            )
            emission = session.scalars(select(SubnetEmission)).one()
            assert int(emission.tao_in_emission_rao) == 63188
            assert int(emission.alpha_out_emission_rao) == 1000000000
            transaction.rollback()
    finally:
        engine.dispose()
