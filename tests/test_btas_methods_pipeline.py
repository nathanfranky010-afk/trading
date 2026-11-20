"""Regime, correlation, and score passes on synthetic blocks inside a rolled-back btis_test transaction."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.analytics import derived
from app.analytics.pipeline import CORRELATIONS, REGIMES, SCORES, latest_status, run_pipeline
from app.api.app import create_app
from app.config.loader import load_config, project_root
from app.config.settings import CorrelationSettings, RegimeSettings, ScoringSettings
from app.database.models import (
    Block,
    CollectionCheckpoint,
    MarketRegime,
    OpportunityScore,
    ScoreComponent,
    SubnetCorrelation,
    SubnetLifecycle,
    SubnetPoolSnapshot,
)
from app.database.partitions import ensure_block_span

from isolation import hide_committed

BASE = 71_000_000
START = datetime(2026, 11, 21, tzinfo=timezone.utc)
STEP = timedelta(seconds=60)
COUNT = 52
TAO = 1_000_000_000


def _settings(**scoring):
    project = load_config(require_database=False, environ={}, env_file=project_root() / "missing.env")
    btas = project.btas.model_copy(
        update={
            "regime": RegimeSettings(lookback="15m", every_buckets=1, min_active_returns=1, vol_baseline_windows=1),
            "correlation": CorrelationSettings(
                windows={"15m": "5m"}, every_buckets={"15m": 1}, min_observations_floor=2, min_active_fraction="0"
            ),
            "scoring": ScoringSettings(
                lookback="15m", every_buckets=1, min_universe=2, min_active_returns=1, min_reserve_tao="0", **scoring
            ),
        }
    )
    return project.model_copy(update={"btas": btas})


def _open():
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    engine = create_engine(url, poolclass=NullPool)
    connection = engine.connect()
    transaction = connection.begin()
    hide_committed(connection, blocks=True, analytics=True)
    for table in ("score_components", "opportunity_scores", "subnet_correlations", "market_regimes"):
        connection.exec_driver_sql(f"DELETE FROM btis.{table}")
    return engine, connection, transaction


def _price(kind: str, index: int) -> int:
    if kind == "up":
        return 5_000_000 + 2_000 * index
    if kind == "down":
        return 9_000_000 - 2_000 * index
    return 7_000_000 + (1_000 if index % 2 else -1_000) + (index % 5) * 10


def _store(session: Session, count: int = COUNT) -> dict[str, SubnetLifecycle]:
    ensure_block_span(session.connection(), BASE, BASE + count + 5)
    for index in range(count):
        session.add(
            Block(
                block_number=BASE + index,
                block_hash=f"0x{index + 7_000:064x}",
                block_time=START + (index - 1) * STEP,
                spec_version=492,
                source="live",
            )
        )
    session.flush()
    lifecycles = {}
    for offset, kind in enumerate(("up", "down", "flat")):
        lifecycle = SubnetLifecycle(
            netuid=950 + offset, registered_at_block=1, mechanism=1, market_kind="alpha_amm", first_seen_block=BASE
        )
        session.add(lifecycle)
        session.flush()
        lifecycles[kind] = lifecycle
        for index in range(count):
            session.add(
                SubnetPoolSnapshot(
                    block_number=BASE + index,
                    lifecycle_id=lifecycle.id,
                    tao_reserve_rao=Decimal((1_000 * (offset + 1)) * TAO),
                    alpha_reserve_rao=Decimal(2_000_000 * TAO),
                    tao_in_emission_rao=Decimal(10 * (offset + 1)),
                    alpha_in_emission_rao=Decimal(20),
                    alpha_out_emission_rao=Decimal(30),
                    spot_price_rao=Decimal(_price(kind, index)),
                    fee_rate=33,
                )
            )
    _ingest(session, count - 1)
    session.flush()
    return lifecycles


def _ingest(session: Session, index: int) -> None:
    row = session.get(CollectionCheckpoint, "live_blocks")
    if row is None:
        row = CollectionCheckpoint(stream="live_blocks")
        session.add(row)
    row.last_block = BASE + index
    row.last_hash = f"0x{index + 7_000:064x}"
    row.spec_version = 492
    session.flush()


def test_regimes_correlations_and_scores_from_stored_candles() -> None:
    engine, connection, transaction = _open()
    try:
        session = Session(bind=connection)
        lifecycles = _store(session)
        ids = [lifecycle.id for lifecycle in lifecycles.values()]
        results = {result.stream: result for result in run_pipeline(session, _settings(), now=START + timedelta(hours=1))}
        assert results[REGIMES].status == "processed", results[REGIMES].detail
        assert results[CORRELATIONS].status == "processed", results[CORRELATIONS].detail
        assert results[SCORES].status == "processed", results[SCORES].detail

        latest = session.scalars(select(func.max(MarketRegime.as_of_block))).one()
        labels = {
            row.lifecycle_id: row
            for row in session.scalars(select(MarketRegime).where(MarketRegime.as_of_block == latest, MarketRegime.scope == "subnet"))
        }
        assert labels[lifecycles["up"].id].label == "bullish"
        assert labels[lifecycles["down"].id].label == "bearish"
        assert labels[lifecycles["flat"].id].label in {"sideways", "uncertain", "high_volatility"}
        assert labels[lifecycles["up"].id].confidence is None
        overall = session.scalars(select(MarketRegime).where(MarketRegime.as_of_block == latest, MarketRegime.scope == "global")).one()
        assert overall.evidence["universe"] == 3 and overall.evidence["breadth"]["bullish"] == 1

        correlations = session.scalars(select(SubnetCorrelation).where(SubnetCorrelation.as_of_block == latest)).all()
        assert len(correlations) == 3 * 2
        assert all(row.lifecycle_a < row.lifecycle_b and row.evidence["interval"] == "5m" for row in correlations)
        assert all(row.observations == 3 for row in correlations)

        scores = session.scalars(select(OpportunityScore).where(OpportunityScore.as_of_block == latest)).all()
        assert {row.lifecycle_id for row in scores} == set(ids)
        published = [row for row in scores if row.score is not None]
        assert published, [row.excluded_reason for row in scores]
        assert sorted(row.rank for row in published) == list(range(1, len(published) + 1))
        for row in published:
            parts = session.scalars(
                select(ScoreComponent).where(ScoreComponent.lifecycle_id == row.lifecycle_id, ScoreComponent.as_of_block == latest)
            ).all()
            assert len(parts) == 7
            assert sum(part.contribution for part in parts) == row.score
            assert all(Decimal(0) <= part.factor_score <= Decimal(100) for part in parts)
        liquidity = {
            part.lifecycle_id: part.factor_score
            for part in session.scalars(
                select(ScoreComponent).where(ScoreComponent.as_of_block == latest, ScoreComponent.factor == "liquidity")
            )
        }
        if all(value is not None for value in liquidity.values()):
            assert liquidity[lifecycles["up"].id] < liquidity[lifecycles["down"].id] < liquidity[lifecycles["flat"].id]
        momentum = session.scalars(
            select(ScoreComponent).where(
                ScoreComponent.as_of_block == latest,
                ScoreComponent.factor == "price_momentum",
                ScoreComponent.lifecycle_id == lifecycles["up"].id,
            )
        ).one()
        assert Decimal(momentum.evidence["raw"]) > 0

        page = TestClient(create_app(lambda: session, auth=None, close_sessions=False)).get("/dashboard", params={"window": "15m"})
        assert page.status_code == 200
        assert "Spearman" in page.text and "Trend t" in page.text and "not a probability" in page.text
    finally:
        transaction.rollback()
        connection.close()
        engine.dispose()


def test_a_later_block_does_not_move_an_earlier_score() -> None:
    engine, connection, transaction = _open()
    try:
        session = Session(bind=connection)
        _store(session, count=40)
        settings = _settings()
        run_pipeline(session, settings, now=START + timedelta(hours=1))
        first = session.scalars(select(func.min(OpportunityScore.as_of_block))).one()
        assert first is not None
        before = {
            (row.lifecycle_id, row.factor): row.factor_score
            for row in session.scalars(select(ScoreComponent).where(ScoreComponent.as_of_block == first))
        }
        bucket = session.get(Block, first).block_time.replace(second=0)
        bucket = bucket - timedelta(minutes=bucket.minute % 5)
        for index in range(40, 46):
            session.add(Block(block_number=BASE + index, block_hash=f"0x{index + 7_000:064x}", block_time=START + (index - 1) * STEP, spec_version=492, source="live"))
        session.flush()
        for lifecycle in session.scalars(select(SubnetLifecycle).where(SubnetLifecycle.netuid.between(950, 952))):
            for index in range(40, 46):
                session.add(
                    SubnetPoolSnapshot(
                        block_number=BASE + index,
                        lifecycle_id=lifecycle.id,
                        tao_reserve_rao=Decimal(999_999 * TAO),
                        alpha_reserve_rao=Decimal(TAO),
                        tao_in_emission_rao=Decimal(10**9),
                        alpha_in_emission_rao=Decimal(20),
                        alpha_out_emission_rao=Decimal(30),
                        spot_price_rao=Decimal(1),
                        fee_rate=33,
                    )
                )
        session.flush()
        derived.scores(session, settings.btas.scoring, settings.btas.score_weights_pct, [derived.AsOf(bucket, first)])
        after = {
            (row.lifecycle_id, row.factor): row.factor_score
            for row in session.scalars(select(ScoreComponent).where(ScoreComponent.as_of_block == first))
        }
        assert after == before
    finally:
        transaction.rollback()
        connection.close()
        engine.dispose()


def test_an_unset_method_block_keeps_its_pass_off() -> None:
    engine, connection, transaction = _open()
    try:
        session = Session(bind=connection)
        _store(session, count=12)
        settings = _settings()
        settings = settings.model_copy(update={"btas": settings.btas.model_copy(update={"scoring": None, "correlation": None})})
        streams = {result.stream for result in run_pipeline(session, settings, now=START + timedelta(hours=1))}
        assert REGIMES in streams and SCORES not in streams and CORRELATIONS not in streams
        page = TestClient(create_app(lambda: session, auth=None, close_sessions=False)).get("/dashboard")
        assert "method_not_configured" in page.text
        assert "btas.scoring is not set" in page.text
    finally:
        transaction.rollback()
        connection.close()
        engine.dispose()


def test_short_history_reports_insufficient_and_stores_nothing() -> None:
    engine, connection, transaction = _open()
    try:
        session = Session(bind=connection)
        _store(session, count=12)
        results = {result.stream: result for result in run_pipeline(session, _settings(), now=START + timedelta(hours=1))}
        for stream in (REGIMES, CORRELATIONS):
            assert results[stream].status == "insufficient_history"
            assert "closed 5m buckets" in results[stream].detail
            assert session.get(CollectionCheckpoint, stream) is None
        assert results[SCORES].status == "insufficient_history"
        assert "analytics_regimes has no checkpoint" in results[SCORES].detail
        assert session.scalar(select(func.count()).select_from(OpportunityScore)) == 0
        assert session.scalar(select(func.count()).select_from(MarketRegime)) == 0
        assert latest_status(session, REGIMES)[0] == "insufficient_history"
        page = TestClient(create_app(lambda: session, auth=None, close_sessions=False)).get("/dashboard")
        assert "insufficient_history" in page.text
        assert "btas.scoring is not set" not in page.text
    finally:
        transaction.rollback()
        connection.close()
        engine.dispose()
