"""Desk routes keep their JSON and describe it with response models."""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.analytics.scoring import SCORE_VERSION
from app.api.app import _candle_item, _dump, create_app
from app.api.btss_read import dump_row
from app.api.desk_contract import (
    CandlePage,
    CoveragePage,
    DeskNames,
    MarketPin,
    MarketScreenPage,
    RankingDetail,
    SignalFactorPage,
    SignalPage,
    TaoUsdQuote,
)
from app.api.dump_openapi import SNAPSHOT, render
from app.application.market_screen import market_screen
from app.application.screening import screen_one
from app.database.models import Block, CollectionCheckpoint, MarketCandle, OpportunityScore, ScoreComponent, Subnet, SubnetLifecycle, SubnetPoolSnapshot
from app.database.models.btss import SignalFactor, Strategy, StrategyCheckpoint, StrategyRun, StrategySignal, StrategyVersion
from app.database.partitions import ensure_block_span
from app.infrastructure.market_screen import SqlMarketScreen
from app.infrastructure.screening import SqlScreeningReader
from app.monitoring.health import CHECKPOINT_STALL, HEARTBEAT_STALE
from tests.isolation import hide_committed

WHEN = datetime(2026, 11, 19, tzinfo=timezone.utc)
LATER = WHEN + timedelta(minutes=5)
FROZEN = datetime(2026, 12, 8, 12, tzinfo=timezone.utc)
BLOCK = 9_812_345
STREAM = "analytics_scores"


def test_the_openapi_snapshot_matches_a_fresh_render() -> None:
    assert SNAPSHOT.read_text(encoding="utf-8") == render()


def test_desk_routes_match_the_previous_documents(monkeypatch) -> None:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    name = make_url(url).database or ""
    if name == "btis" or not name.endswith("_test"):
        pytest.fail(f"database name must end with _test, got {name!r}")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            hide_committed(connection)
            connection.exec_driver_sql("UPDATE btis.subnet_lifecycles SET first_seen_block = 2000000000")
            ensure_block_span(connection, BLOCK, BLOCK + 1)
            session = Session(bind=connection)
            lifecycle = SubnetLifecycle(
                netuid=401,
                registered_at_block=1,
                mechanism=1,
                market_kind="alpha_amm",
                first_seen_block=BLOCK,
            )
            session.add(lifecycle)
            session.flush()
            session.add(
                Block(
                    block_number=BLOCK,
                    block_hash=f"0x{BLOCK:064x}",
                    parent_hash=f"0x{BLOCK - 1:064x}",
                    block_time=WHEN,
                    spec_version=493,
                    extrinsic_count=0,
                    event_count=0,
                    source="backfill",
                )
            )
            session.add(
                Subnet(netuid=401, lifecycle_id=lifecycle.id, market_kind="alpha_amm", name="Contract", as_of_block=BLOCK)
            )
            session.add(
                SubnetPoolSnapshot(
                    block_number=BLOCK,
                    lifecycle_id=lifecycle.id,
                    tao_reserve_rao=Decimal(5),
                    spot_price_rao=Decimal(7),
                )
            )
            session.add(
                OpportunityScore(
                    lifecycle_id=lifecycle.id,
                    as_of_block=BLOCK,
                    score_version=SCORE_VERSION,
                    score=Decimal(80),
                    excluded_reason=None,
                    rank=1,
                )
            )
            session.add(
                ScoreComponent(
                    lifecycle_id=lifecycle.id,
                    as_of_block=BLOCK,
                    score_version=SCORE_VERSION,
                    factor="flow",
                    weight_pct=Decimal(25),
                    factor_score=Decimal(80),
                    contribution=Decimal(20),
                    evidence=None,
                )
            )
            session.add(CollectionCheckpoint(stream=STREAM, last_block=BLOCK, updated_at=WHEN))
            session.add(Strategy(id="momentum", name="momentum", status="RESEARCH", validation_status="UNVALIDATED"))
            session.flush()
            version = StrategyVersion(strategy_id="momentum", version="0", code_hash="code", config_hash="config", created_at=WHEN)
            session.add(version)
            session.flush()
            run = StrategyRun(version_id=version.id, evaluated_at=WHEN, watermark_block=BLOCK, status="completed")
            session.add(run)
            session.flush()
            session.add(StrategyCheckpoint(consumer="btss_registry", watermark_block=BLOCK, updated_at=WHEN))
            session.add(
                StrategySignal(
                    signal_id="sig-contract",
                    run_id=run.id,
                    version_id=version.id,
                    lifecycle_id=lifecycle.id,
                    netuid=lifecycle.netuid,
                    action="BUY",
                    score_is_probability=False,
                    as_of_block=BLOCK,
                    as_of=WHEN,
                    reference_price_rao=Decimal(20),
                    entry_quote_rao=Decimal(19),
                    data_quality="incomplete",
                    validation_status="UNVALIDATED",
                    execution_enabled=False,
                    input_version="v0",
                )
            )
            session.flush()
            session.add(
                SignalFactor(
                    signal_id="sig-contract",
                    name="return",
                    value=Decimal(1),
                    weight=None,
                    contribution=None,
                    source_id="closes",
                )
            )
            for moment, close in ((WHEN, Decimal(7)), (LATER, Decimal(8))):
                session.add(
                    MarketCandle(
                        candle_basis="spot_state",
                        interval="5m",
                        bucket_start=moment,
                        lifecycle_id=lifecycle.id,
                        open_price_rao=close,
                        high_price_rao=close,
                        low_price_rao=close,
                        close_price_rao=close,
                    )
                )
            session.flush()
            quote = {"available": True, "price_usd": "198.57", "source": "warehouse", "observed_at": WHEN.isoformat()}
            monkeypatch.setattr("app.api.app.quote_document", lambda _session: quote)
            client = TestClient(create_app(lambda: session, auth=None, close_sessions=False))

            pin = client.get("/v1/market/pin")
            historical_pin = {"block_number": BLOCK, "block_hash": f"0x{BLOCK:064x}", "block_time": WHEN.isoformat()}
            assert pin.status_code == 200
            assert list(pin.json())[:3] == list(historical_pin)
            assert {key: pin.json()[key] for key in historical_pin} == historical_pin
            assert pin.json()["score_version"] == SCORE_VERSION
            assert pin.content == _wire({**historical_pin, "score_version": SCORE_VERSION})
            MarketPin.model_validate(pin.json())

            screen = market_screen(
                SqlMarketScreen(session),
                block=BLOCK,
                version=SCORE_VERSION,
                allowed_versions=frozenset({SCORE_VERSION}),
                limit=100,
            )
            screen_before = {
                "decision": screen.decision,
                "counts": screen.counts,
                "rows": list(screen.rows),
                "next_cursor": screen.next_cursor,
            }
            screen_response = client.get("/v1/market/screen", params={"block": BLOCK, "version": SCORE_VERSION, "limit": 100})
            assert screen_response.content == _wire(screen_before)
            MarketScreenPage.model_validate(screen_response.json())

            names_before = {"rows": [{"lifecycle_id": lifecycle.id, "netuid": 401, "name": "Contract"}]}
            names = client.get("/v1/desk/names")
            assert names.content == _wire(names_before)
            DeskNames.model_validate(names.json())

            tao = client.get("/v1/desk/tao-usd")
            assert tao.content == _wire(quote)
            TaoUsdQuote.model_validate(tao.json())

            checkpoints = session.scalars(
                select(CollectionCheckpoint).where(CollectionCheckpoint.stream.like("analytics_%"))
            ).all()
            coverage_before = {"rows": [_dump(row) for row in checkpoints], "next_cursor": None}
            coverage = client.get("/v1/coverage")
            assert coverage.content == _wire(coverage_before)
            CoveragePage.model_validate(coverage.json())

            candles = session.scalars(
                select(MarketCandle)
                .where(
                    MarketCandle.lifecycle_id == lifecycle.id,
                    MarketCandle.interval == "5m",
                    MarketCandle.candle_basis == "spot_state",
                )
                .order_by(MarketCandle.bucket_start.desc())
                .limit(300)
            ).all()
            candle_before = {
                "basis": "spot_state",
                "interval": "5m",
                "items": [_candle_item(row) for row in candles],
                "note": None,
            }
            candle_response = client.get(
                "/v1/candles",
                params={"lifecycle_id": lifecycle.id, "interval": "5m", "basis": "spot_state"},
            )
            assert candle_response.content == _wire(candle_before)
            assert len(candle_response.json()["items"]) == 2
            CandlePage.model_validate(candle_response.json())
            oldest = client.get(
                "/v1/candles",
                params={"lifecycle_id": lifecycle.id, "interval": "5m", "basis": "spot_state", "order": "asc"},
            )
            assert [item["bucket_start"] for item in oldest.json()["items"]] == [
                WHEN.isoformat(),
                LATER.isoformat(),
            ]
            window = client.get(
                "/v1/candles",
                params={
                    "lifecycle_id": lifecycle.id,
                    "interval": "5m",
                    "basis": "spot_state",
                    "start": LATER.isoformat(),
                    "end": LATER.isoformat(),
                },
            )
            assert [item["bucket_start"] for item in window.json()["items"]] == [LATER.isoformat()]
            assert client.get(
                "/v1/candles",
                params={"lifecycle_id": lifecycle.id, "interval": "5m", "basis": "spot_state", "order": "sideways"},
            ).status_code == 400

            signal = session.get(StrategySignal, "sig-contract")
            signal_before = {"rows": [dump_row(signal)], "next_cursor": None}
            signal_response = client.get("/v1/signals", params={"lifecycle_id": lifecycle.id, "limit": 50})
            assert signal_response.content == _wire(signal_before)
            parsed = SignalPage.model_validate(signal_response.json())
            assert parsed.rows[0].action == "BUY"
            assert parsed.rows[0].reference_price_rao == "20"

            factor = session.scalars(select(SignalFactor).where(SignalFactor.signal_id == "sig-contract")).one()
            factor_before = {"rows": [dump_row(factor)], "next_cursor": None}
            factor_response = client.get("/v1/signals/sig-contract/factors")
            assert factor_response.content == _wire(factor_before)
            SignalFactorPage.model_validate(factor_response.json())

            monkeypatch.setattr("app.api.app.datetime", _Frozen)
            detail = screen_one(
                SqlScreeningReader(session),
                stream=STREAM,
                lifecycle_id=lifecycle.id,
                consistent=True,
                now=FROZEN,
                stale_after=HEARTBEAT_STALE,
                stall_after=CHECKPOINT_STALL,
            )
            detail_before = {"row": detail.rows[0], "components": list(detail.components), "coverage": detail.coverage}
            detail_response = client.get(f"/v1/rankings/opportunities/{lifecycle.id}")
            assert detail_response.content == _wire(detail_before)
            RankingDetail.model_validate(detail_response.json())
            transaction.rollback()
    finally:
        engine.dispose()


def _wire(document: dict) -> bytes:
    return json.dumps(document, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


class _Frozen(datetime):
    @classmethod
    def now(cls, tz=None):  # noqa: ARG003
        return FROZEN
