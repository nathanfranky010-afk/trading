"""Flow sums match classified trades. A transfer is not buy or sell volume."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.analytics.capital_flows.compute import (
    ReservePoint,
    classify_stake,
    flow_rows,
    store_flows,
)
from app.analytics.whale_tracking.compute import whale_hits
from app.database.models import CapitalFlow, SubnetLifecycle

START = datetime(2026, 11, 19, tzinfo=timezone.utc)
TAO = 3_989_600_000
FEE = 2_008_953
TAO_NET = TAO - FEE
SELL_TAO = 5_000_000
ALPHA_FIELD = 1_214_498_135
SELL_FEE = 611_865
COLD = "5DM2fAe1Tfmc9jxn2Yz8hshJUXzGeU2ZSdXYFyJgFQWA5rvo"


def _buy():
    assert (TAO * 33) // 65535 == FEE
    return classify_stake(
        "StakeAdded",
        (COLD, "hot", TAO, 1000, 64, FEE),
        market_kind="alpha_amm",
        lifecycle_id=1,
        block_number=10,
        event_index=1,
        block_time=START,
    )


def _sell():
    assert (ALPHA_FIELD + SELL_FEE) * 33 // 65535 == SELL_FEE
    return classify_stake(
        "StakeRemoved",
        (COLD, "hot", SELL_TAO, ALPHA_FIELD, 83, SELL_FEE),
        market_kind="alpha_amm",
        lifecycle_id=2,
        block_number=11,
        event_index=2,
        block_time=START + timedelta(seconds=30),
    )


def _transfer():
    return classify_stake(
        "StakeRemoved",
        (COLD, "hot", 1000, 1000, 64, 0),
        market_kind="alpha_amm",
        lifecycle_id=1,
        block_number=12,
        event_index=3,
        block_time=START + timedelta(seconds=40),
        companion_events=frozenset({"StakeTransferred"}),
    )


def test_buy_sell_and_transfer_reconcile() -> None:
    buy, sell, transfer = _buy(), _sell(), _transfer()
    assert buy is not None and buy.tx_type == "alpha_buy" and buy.tao_net_rao == TAO_NET
    assert sell is not None and sell.tx_type == "alpha_sell"
    assert transfer is not None and transfer.tx_type == "stake_transfer"
    rows = flow_rows(
        (1, 2),
        frozenset({1, 2}),
        (buy, sell, transfer),
        (
            ReservePoint(1, START, 1_000),
            ReservePoint(1, START + timedelta(seconds=50), 1_000 + TAO_NET),
        ),
        interval="5m",
        as_of_time=START + timedelta(seconds=300),
    )
    by_id = {row.lifecycle_id: row for row in rows}
    assert by_id[1].user_buy_tao_rao == Decimal(TAO_NET)
    assert by_id[1].user_sell_tao_rao == Decimal(0)
    assert by_id[1].transfer_tao_equivalent_rao == Decimal(1000)
    assert by_id[2].user_sell_tao_rao == Decimal(SELL_TAO)
    assert by_id[1].user_buy_tao_rao + by_id[2].user_buy_tao_rao == Decimal(TAO_NET)
    assert by_id[1].protocol_residual_tao_rao == Decimal(0)
    assert by_id[1].relative_strength == Decimal(TAO_NET) / Decimal(TAO_NET - SELL_TAO)
    assert by_id[1].rotating_wallet_count == 1


def test_same_lifecycle_round_trip_is_not_rotation() -> None:
    buy = _buy()
    sell = classify_stake(
        "StakeRemoved",
        (COLD, "hot", SELL_TAO, ALPHA_FIELD, 64, SELL_FEE),
        market_kind="alpha_amm",
        lifecycle_id=1,
        block_number=11,
        event_index=4,
        block_time=START + timedelta(seconds=20),
    )
    rows = flow_rows((1,), frozenset({1}), (buy, sell), (), interval="5m", as_of_time=START + timedelta(seconds=300))
    assert rows[0].rotating_wallet_count == 0


def test_unscanned_lifecycle_does_not_become_zero() -> None:
    rows = flow_rows(
        (1, 2),
        frozenset({1}),
        (_buy(),),
        (),
        interval="5m",
        as_of_time=START + timedelta(seconds=300),
    )
    by_id = {row.lifecycle_id: row for row in rows}
    assert by_id[2].user_buy_tao_rao is None
    assert by_id[1].relative_strength is None
    assert by_id[1].rotating_wallet_count is None


def test_transfer_is_not_a_large_trade() -> None:
    buy, transfer = _buy(), _transfer()
    assert whale_hits((buy, transfer), absolute_tao=Decimal(1000)) == []
    hits = whale_hits((buy, transfer), absolute_tao=Decimal("0.000001"))
    kinds = {hit.event_type for hit in hits}
    assert "large_buy" in kinds
    assert "large_transfer" in kinds
    assert "large_sell" not in kinds


def test_failed_fee_is_not_a_trade() -> None:
    assert (
        classify_stake(
            "StakeAdded",
            (COLD, "hot", TAO, 1000, 64, FEE + 1),
            market_kind="alpha_amm",
            lifecycle_id=1,
            block_number=10,
            event_index=1,
            block_time=START,
        )
        is None
    )


def test_flow_row_stores_once() -> None:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            session = Session(bind=connection)
            lifecycle = SubnetLifecycle(
                netuid=203,
                registered_at_block=1,
                mechanism=1,
                market_kind="alpha_amm",
                first_seen_block=1,
            )
            session.add(lifecycle)
            session.flush()
            buy = classify_stake(
                "StakeAdded",
                (COLD, "hot", TAO, 1000, 203, FEE),
                market_kind="alpha_amm",
                lifecycle_id=lifecycle.id,
                block_number=10,
                event_index=1,
                block_time=START,
            )
            rows = flow_rows(
                (lifecycle.id,),
                frozenset({lifecycle.id}),
                (buy,),
                (),
                interval="5m",
                as_of_time=START + timedelta(seconds=300),
            )
            store_flows(session, rows)
            store_flows(session, rows)
            session.flush()
            stored = session.scalars(select(CapitalFlow).where(CapitalFlow.lifecycle_id == lifecycle.id)).all()
            assert len(stored) == 1
            assert stored[0].user_buy_tao_rao == Decimal(TAO_NET)
            transaction.rollback()
    finally:
        engine.dispose()
