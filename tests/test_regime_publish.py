"""Regime can store one signal per target, and the map reaches the rule when it is on."""

from __future__ import annotations

import os
from dataclasses import replace
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.config.loader import project_root
from app.database.models import Block, MarketRegime, SubnetLifecycle, SubnetPoolSnapshot
from app.database.models.btss import StrategySignal, StrategyVersion
from app.database.partitions import ensure_block_span
from app.strategy.configuration import normalize
from app.strategy.contracts import RegimeObservation
from app.strategy.publish import INPUT_VERSION, _History, _decision_context, _evaluate_block, research_registry
from app.strategy.regime import RegimeFilter

WHEN = datetime(2026, 12, 6, 18, tzinfo=timezone.utc)
BLOCK = 9_665_276


def test_enabled_regime_map_reaches_the_rule() -> None:
    context = _decision_context(
        SimpleNamespace(id=31, netuid=7, mechanism=1, market_kind="alpha_amm", registered_at_block=1, ended_block=None),
        SimpleNamespace(block_number=BLOCK, block_hash="h", block_time=WHEN, spec_version=493),
        SimpleNamespace(
            spot_price_rao=Decimal(1_000_000),
            fee_rate=0,
            tao_reserve_rao=Decimal(1_000_000_000),
            alpha_reserve_rao=Decimal(1_000_000_000),
        ),
        "config",
        _History(
            {},
            {},
            {},
            {},
            {
                31: (
                    RegimeObservation(BLOCK - 1, "sideways", None, "complete"),
                    RegimeObservation(BLOCK, "sideways", None, "complete"),
                )
            },
            {},
        ),
        regime_map={"sideways": "range_bound"},
        regime_map_enabled=True,
    )
    assert context.regime == "range_bound"
    assert {item.label for item in context.regime_history} == {"range_bound"}
    rule = RegimeFilter()
    rule.validate_config({})
    mean = rule.evaluate(replace(context, target_strategy="mean_reversion"))
    momentum = rule.evaluate(replace(context, target_strategy="momentum"))
    assert mean.reasons == ("compatible", "range_bound")
    assert momentum.reasons == ("incompatible", "range_bound")
    assert "unknown" not in mean.reasons
    plain = _decision_context(
        SimpleNamespace(id=31, netuid=7, mechanism=1, market_kind="alpha_amm", registered_at_block=1, ended_block=None),
        SimpleNamespace(block_number=BLOCK, block_hash="h", block_time=WHEN, spec_version=493),
        SimpleNamespace(
            spot_price_rao=Decimal(1_000_000),
            fee_rate=0,
            tao_reserve_rao=Decimal(1_000_000_000),
            alpha_reserve_rao=Decimal(1_000_000_000),
        ),
        "config",
        _History(
            {},
            {},
            {},
            {},
            {31: (RegimeObservation(BLOCK - 1, "sideways", None, "complete"), RegimeObservation(BLOCK, "sideways", None, "complete"))},
            {},
        ),
        regime_map={"sideways": "range_bound"},
        regime_map_enabled=False,
    )
    assert plain.regime == "sideways"
    assert rule.evaluate(replace(plain, target_strategy="mean_reversion")).reasons == ("unknown",)


def test_regime_publishes_one_signal_per_target_at_one_block() -> None:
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
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            session = Session(bind=connection)
            ensure_block_span(connection, BLOCK, BLOCK)
            session.add(Block(block_number=BLOCK, block_hash="0xregime", block_time=WHEN, spec_version=493, source="live"))
            session.flush()
            lifecycle = SubnetLifecycle(
                netuid=931,
                registered_at_block=1,
                mechanism=1,
                market_kind="alpha_amm",
                first_seen_block=BLOCK,
            )
            session.add(lifecycle)
            session.flush()
            session.add(
                SubnetPoolSnapshot(
                    block_number=BLOCK,
                    lifecycle_id=lifecycle.id,
                    tao_reserve_rao=Decimal(1_000_000_000),
                    alpha_reserve_rao=Decimal(2_000_000_000),
                    spot_price_rao=Decimal(1_000_000),
                )
            )
            for number in (BLOCK - 1, BLOCK):
                session.add(
                    MarketRegime(
                        scope="subnet",
                        lifecycle_id=lifecycle.id,
                        as_of_block=number,
                        model_version="btas-regime-v2",
                        label="sideways",
                    )
                )
            canonical = normalize("regime", {}).canonical
            version = session.scalars(
                select(StrategyVersion).where(StrategyVersion.strategy_id == "regime", StrategyVersion.version == "0")
            ).first()
            if version is not None:
                version.config_hash = canonical
            session.execute(text("DELETE FROM btss.strategy_selections WHERE strategy_id = 'regime'"))
            session.flush()
            stored, rejected = _evaluate_block(
                session,
                research_registry(),
                [lifecycle],
                session.get(Block, BLOCK),
                WHEN,
                only="regime",
                input_version=INPUT_VERSION,
            )
            rows = session.scalars(select(StrategySignal).where(StrategySignal.lifecycle_id == lifecycle.id)).all()
            assert rejected == 0
            assert stored == 2
            assert len(rows) == 2
            assert {row.target_strategy for row in rows} == {"mean_reversion", "momentum"}
            assert len({row.signal_id for row in rows}) == 2
            assert {row.input_version for row in rows} == {INPUT_VERSION}
            assert all(row.execution_enabled is False for row in rows)
            transaction.rollback()
    finally:
        engine.dispose()
