"""Capital-flow identities. The database case rolls back."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from isolation import hide_committed
from sqlalchemy.pool import NullPool

from app.config.loader import project_root
from app.database.models import CapitalFlow, SubnetLifecycle
from app.processing.flows import FORMULA_VERSION, INTERVALS, FlowInput, build_all_intervals, store_flows
from app.processing.trades import classify_stake

FIXTURES = project_root() / "tests" / "fixtures" / "chain" / "spec-491"
WHEN = datetime(2026, 11, 19, 14, 37, 12, tzinfo=timezone.utc)


def _dynamic() -> dict:
    return json.loads((FIXTURES / "dynamic_1.json").read_text(encoding="utf-8"))


def test_injection_only_flow_keeps_user_flow_at_zero() -> None:
    info = _dynamic()
    reserve = int(info["tao_in"])
    injection = int(info["tao_in_emission"])
    rows = build_all_intervals(
        [
            FlowInput(
                lifecycle_id=1,
                scanned=True,
                reserve_first_rao=reserve,
                reserve_last_rao=reserve + injection,
                emission_tao_in_rao=injection,
                emission_alpha_in_rao=int(info["alpha_in_emission"]),
                emission_alpha_out_rao=int(info["alpha_out_emission"]),
            )
        ],
        universe={1, 2},
        when=WHEN,
    )
    assert len(rows) == len(INTERVALS) == 8
    assert {row.interval for row in rows} == set(INTERVALS)
    for row in rows:
        assert row.formula_version == FORMULA_VERSION
        assert row.user_buy_tao_rao == 0
        assert row.user_sell_tao_rao == 0
        assert row.user_net_tao_rao == 0
        assert row.reserve_delta_tao_rao == injection
        assert row.protocol_residual_tao_rao == injection
        assert row.relative_strength is None


def test_a_missing_subnet_nulls_relative_strength() -> None:
    added = json.loads((FIXTURES / "stake_added.json").read_text(encoding="utf-8"))["sample"]
    buy = classify_stake("StakeAdded", added, market_kind="alpha_amm")
    assert buy is not None
    covered = build_all_intervals(
        [FlowInput(lifecycle_id=64, scanned=True, buys=[buy])],
        universe={64},
        when=WHEN,
    )
    assert covered[0].relative_strength == 1
    missing = build_all_intervals(
        [FlowInput(lifecycle_id=64, scanned=True, buys=[buy])],
        universe={64, 1},
        when=WHEN,
    )
    assert all(row.relative_strength is None for row in missing)
    assert all(row.user_net_tao_rao == buy.tao_net_rao for row in missing)


def test_rotation_requires_two_lifecycles() -> None:
    added = json.loads((FIXTURES / "stake_added.json").read_text(encoding="utf-8"))["sample"]
    removed = json.loads((FIXTURES / "stake_removed.json").read_text(encoding="utf-8"))["sample"]
    buy = classify_stake("StakeAdded", added, market_kind="alpha_amm")
    sell = classify_stake("StakeRemoved", removed, market_kind="alpha_amm")
    assert buy is not None and sell is not None
    moved = classify_stake(
        "StakeRemoved",
        [buy.coldkey, buy.hotkey, sell.tao_rao, sell.alpha_rao, 64, sell.fee_rao],
        market_kind="alpha_amm",
    )
    assert moved is not None
    same = build_all_intervals(
        [FlowInput(lifecycle_id=64, scanned=True, buys=[buy], sells=[moved])],
        universe={64},
        when=WHEN,
    )
    assert same[0].rotating_wallet_count == 0
    split = build_all_intervals(
        [
            FlowInput(lifecycle_id=64, scanned=True, buys=[buy]),
            FlowInput(lifecycle_id=83, scanned=True, sells=[moved]),
        ],
        universe={64, 83},
        when=WHEN,
    )
    assert {row.rotating_wallet_count for row in split} == {1}


def _database_url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    name = make_url(url).database
    if not name or not name.endswith("_test"):
        pytest.fail(f"database name must end with _test, got {name!r}")
    return url


def test_flow_rows_keep_the_formula_version() -> None:
    url = _database_url()
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    info = _dynamic()
    reserve = int(info["tao_in"])
    injection = int(info["tao_in_emission"])
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            hide_committed(connection, analytics=True)
            session = Session(bind=connection)
            lifecycle = SubnetLifecycle(
                netuid=1,
                registered_at_block=1_497_824,
                mechanism=1,
                market_kind="alpha_amm",
                first_seen_block=9_000_500,
            )
            session.add(lifecycle)
            session.flush()
            rows = build_all_intervals(
                [
                    FlowInput(
                        lifecycle_id=lifecycle.id,
                        scanned=True,
                        reserve_first_rao=reserve,
                        reserve_last_rao=reserve + injection,
                        emission_tao_in_rao=injection,
                    )
                ],
                universe={lifecycle.id},
                when=WHEN,
            )
            store_flows(session, rows)
            stored = session.scalars(select(CapitalFlow)).all()
            assert len(stored) == 8
            assert {row.formula_version for row in stored} == {FORMULA_VERSION}
            assert {int(row.protocol_residual_tao_rao) for row in stored} == {injection}
            assert {int(row.user_net_tao_rao) for row in stored} == {0}
            transaction.rollback()
    finally:
        engine.dispose()
