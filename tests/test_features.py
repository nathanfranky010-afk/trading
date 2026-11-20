"""Point-in-time features and the export manifest."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from isolation import hide_committed
from sqlalchemy.pool import NullPool

from app.config.loader import project_root
from app.core.errors import QualityError
from app.database.models import SubnetLifecycle, TechnicalIndicator, TradingFeature
from app.processing.features import (
    FEATURE_VERSION,
    ClosePoint,
    export_features,
    feature_view,
    load_feature_export,
    sma,
    view_row,
    vwap,
)

WHEN = datetime(2026, 11, 19, 14, 35, tzinfo=timezone.utc)


def _closes() -> list[ClosePoint]:
    return [
        ClosePoint(1, 10),
        ClosePoint(2, 20),
        ClosePoint(3, 30),
    ]


def test_a_feature_ignores_blocks_after_its_as_of() -> None:
    closes = _closes()
    before = feature_view(closes, as_of_block=2, sma_length=2)
    closes.append(ClosePoint(4, 99))
    after = feature_view(closes, as_of_block=2, sma_length=2)
    assert before == after
    assert before.sma == Decimal(15)
    assert before.close_rao == 20
    assert feature_view(closes, as_of_block=2, sma_length=3).sma is None
    assert sma([10, 20], 3) is None
    assert vwap(None, None) is None
    assert vwap(10, 0) is None
    assert vwap(10, 4) == Decimal("2.5")


def test_export_keeps_ended_lifecycles_and_rejects_a_newer_as_of(tmp_path) -> None:
    early = feature_view(_closes(), as_of_block=2, sma_length=2)
    later = feature_view(_closes(), as_of_block=3, sma_length=3)
    rows = [
        view_row(early, lifecycle_id=1, ended_block=3, bucket_start=WHEN),
        view_row(later, lifecycle_id=2, ended_block=None, bucket_start=WHEN),
    ]
    export_features(rows, tmp_path, max_as_of=3)
    loaded = load_feature_export(tmp_path)
    assert set(loaded["lifecycle_id"]) == {1, 2}
    assert int(loaded.loc[loaded["lifecycle_id"] == 1, "ended_block"].iloc[0]) == 3
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["max_as_of"] == 3
    assert manifest["schema_version"] == FEATURE_VERSION
    with pytest.raises(QualityError, match="manifest maximum"):
        export_features(rows, tmp_path / "late", max_as_of=2)


def _database_url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    name = make_url(url).database
    if not name or not name.endswith("_test"):
        pytest.fail(f"database name must end with _test, got {name!r}")
    return url


def test_short_window_indicator_is_null() -> None:
    url = _database_url()
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    view = feature_view(_closes(), as_of_block=2, sma_length=3)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            hide_committed(connection)
            session = Session(bind=connection)
            lifecycle = SubnetLifecycle(
                netuid=1,
                registered_at_block=1_497_824,
                mechanism=1,
                market_kind="alpha_amm",
                first_seen_block=2,
                ended_block=3,
            )
            session.add(lifecycle)
            session.flush()
            session.add(
                TechnicalIndicator(
                    lifecycle_id=lifecycle.id,
                    interval="1m",
                    bucket_start=WHEN,
                    indicator="sma",
                    parameter_set='{"length":3}',
                    value=None if view.sma is None else Decimal(view.sma),
                    inputs_ready=view.sma is not None,
                )
            )
            session.add(
                TradingFeature(
                    lifecycle_id=lifecycle.id,
                    interval="1m",
                    bucket_start=WHEN,
                    as_of_block=view.as_of_block,
                    feature_version=FEATURE_VERSION,
                    close_rao=None if view.close_rao is None else Decimal(view.close_rao),
                    sma=view.sma,
                    ema=None,
                    rsi=None,
                    macd=None,
                    bollinger_mid=None,
                    bollinger_upper=None,
                    bollinger_lower=None,
                    atr=None,
                    vwap=view.vwap,
                    available_at=WHEN,
                    availability_basis="block_time",
                    source_max_block=view.source_max_block,
                    quality_flags=list(view.quality_flags),
                )
            )
            session.flush()
            indicator = session.scalars(select(TechnicalIndicator)).one()
            feature = session.scalars(select(TradingFeature)).one()
            assert indicator.inputs_ready is False
            assert indicator.value is None
            assert feature.sma is None
            assert feature.vwap is None
            assert feature.rsi is None
            assert lifecycle.ended_block == 3
            transaction.rollback()
    finally:
        engine.dispose()
