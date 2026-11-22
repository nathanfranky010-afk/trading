"""Return-shock anomalies. The database case rolls back."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from isolation import hide_committed
from sqlalchemy.pool import NullPool

from app.config.loader import load_config, project_root
from app.config.settings import AnomalySettings
from app.database.models import DataQualityIssue, MarketAnomaly, MarketCandle, SubnetLifecycle
from app.processing.anomalies import (
    close_window_stats,
    mad_score,
    percent_change,
    prior_zscore,
    record_return,
    restabilize_open_returns,
    score_return,
    volume_ratio,
    zscore,
)

WHEN = datetime(2026, 11, 19, 14, 35, tzinfo=timezone.utc)
SETTINGS = AnomalySettings()


def _baseline() -> list[Decimal]:
    return [Decimal(1), Decimal(-1)] * 15


def _shock() -> list[Decimal]:
    return _baseline() + [Decimal(100)]


def test_scores_follow_the_documented_rules() -> None:
    flat_then_move = [Decimal(1)] * 29 + [Decimal(100)]
    # The current value sits inside its own window, so |z| cannot exceed sqrt(29).
    assert abs(zscore(flat_then_move, min_points=30) - Decimal(29).sqrt()) < Decimal("1e-20")
    assert zscore([Decimal(1)] * 30, min_points=30) is None
    assert zscore(flat_then_move[:29], min_points=30) is None
    assert zscore(flat_then_move[:-1] + [None], min_points=30) is None
    assert percent_change(Decimal(15), Decimal(10)) == Decimal("0.5")
    assert percent_change(None, Decimal(10)) is None
    assert volume_ratio(Decimal(10), [Decimal(2), Decimal(4)]) == Decimal(10) / Decimal(3)
    window = [Decimal(point) for point in range(1, 30)] + [Decimal(1000)]
    assert mad_score(window, min_points=30) is not None
    assert mad_score([Decimal(1)] * 10, min_points=30) is None


def test_prior_zscore_excludes_the_scored_value_from_its_baseline() -> None:
    # Prior mean 0, population std 1, so z equals the scored value.
    assert prior_zscore(_baseline() + [Decimal(5)], min_points=30) == Decimal(5)
    assert prior_zscore(_baseline() + [Decimal(7)], min_points=30) == Decimal(7) > Decimal(29).sqrt()
    assert prior_zscore(_baseline() + [Decimal(-2)], min_points=30, min_active=30) == Decimal(-2)
    assert prior_zscore(_baseline(), min_points=30) is None
    assert prior_zscore([Decimal(0)] * 30 + [Decimal(1)], min_points=30) is None
    assert prior_zscore(_baseline()[:-1] + [None, Decimal(5)], min_points=30) is None
    nine_active = [Decimal(1)] * 9 + [Decimal(0)] * 21
    assert prior_zscore(nine_active + [Decimal(9)], min_points=30, min_active=10) is None
    assert prior_zscore(nine_active + [Decimal(9)], min_points=30, min_active=9) is not None


def test_a_flat_baseline_opens_no_shock_and_critical_is_reachable() -> None:
    assert score_return([Decimal(1)] * 30 + [Decimal(100)], SETTINGS) is None
    shock = score_return(_shock(), SETTINGS)
    assert shock.observed_value == Decimal(100)
    assert shock.severity == "critical"
    assert shock.parameters["baseline"] == "prior"
    assert shock.parameters["min_active_returns"] == 10
    assert shock.parameters["min_return_std"] == "0.00001"


def test_lifecycle_16_window_reproduces_the_stored_zscore() -> None:
    closes = [
        16369118, 16369510, 16369898, 16370493, 16370880, 16371265, 16371657, 16372049,
        16372771, 16373119, 16373511, 16373903, 16374295, 16374687, 16375079, 16375704,
        16376069, 16376450, 16376842, 16377540, 16377932, 16378159, 16378551, 16378937,
        16379329, 16380017, 16379796, 16380132, 16380519, 16381198, 16381579, 16347403,
    ]
    stats = close_window_stats(closes)
    assert stats is not None
    returned, deviation, score = stats
    assert returned == Decimal("-0.002086245776429732445205678891")
    assert deviation > Decimal("0.00001")
    assert score == Decimal("-204.1475113283358367096612489")
    assert score_return([Decimal("0.000003")] * 30 + [Decimal("-0.002")], SETTINGS) is None


def test_a_near_flat_baseline_stores_no_zscore() -> None:
    drift = [Decimal("0.000003") if index % 2 == 0 else Decimal("0.0000032") for index in range(30)]
    drift.append(Decimal("-0.002238"))
    raw = prior_zscore(drift, min_points=30, min_active=10)
    assert raw is not None and abs(raw) > Decimal(1000)
    assert score_return(drift, SETTINGS) is None
    assert prior_zscore(drift, min_points=30, min_active=10, min_std=Decimal("0.00001")) is None


def _database_url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    name = make_url(url).database
    if not name or not name.endswith("_test"):
        pytest.fail(f"database name must end with _test, got {name!r}")
    return url


def test_overlapping_windows_open_one_row_and_a_null_price_does_not_score() -> None:
    url = _database_url()
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    project = load_config(
        project_root() / "config" / "base.yaml",
        require_database=False,
        environ={},
        env_file=project_root() / "missing.env",
    )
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
                first_seen_block=9_000_600,
            )
            session.add(lifecycle)
            session.flush()
            missing = _shock()[:-1] + [None]
            assert record_return(
                session,
                lifecycle_id=lifecycle.id,
                bucket_start=WHEN,
                values=missing,
                settings=project.anomalies,
                opened_at=WHEN,
            ) == "missing_price"
            assert session.scalar(select(func.count()).select_from(MarketAnomaly)) == 0
            issue = session.scalars(select(DataQualityIssue)).one()
            assert issue.issue_code == "missing_price"

            assert record_return(
                session,
                lifecycle_id=lifecycle.id,
                bucket_start=WHEN,
                values=_shock(),
                settings=project.anomalies,
                opened_at=WHEN,
            ) == "opened"
            assert record_return(
                session,
                lifecycle_id=lifecycle.id,
                bucket_start=WHEN,
                values=_shock(),
                settings=project.anomalies,
                opened_at=WHEN,
            ) == "duplicate"
            row = session.scalars(select(MarketAnomaly)).one()
            assert row.detector == "return_shock"
            assert row.method == "zscore"
            assert row.status == "open"
            assert row.parameters["min_points"] == 30
            assert row.observed_value is not None
            assert row.threshold == Decimal("4")
            assert abs(row.observed_value) >= row.threshold
            assert row.evidence["return"] == "100"
            assert row.evidence["points"] == 31

            drift_bucket = WHEN + timedelta(minutes=5 * 31)
            for index in range(32):
                close = Decimal(7_080_000 + index) if index < 31 else Decimal(7_064_000)
                session.add(
                    MarketCandle(
                        candle_basis="spot_state",
                        interval="5m",
                        bucket_start=WHEN + timedelta(minutes=5 * index),
                        lifecycle_id=lifecycle.id,
                        open_price_rao=close,
                        high_price_rao=close,
                        low_price_rao=close,
                        close_price_rao=close,
                    )
                )
            session.add(
                MarketAnomaly(
                    detector="return_shock",
                    lifecycle_id=lifecycle.id,
                    bucket_start=drift_bucket,
                    method="zscore",
                    parameters={"baseline": "prior"},
                    observed_value=Decimal("-14593"),
                    threshold=Decimal("4"),
                    severity="critical",
                    opened_at=drift_bucket,
                    evidence={"points": 31},
                    status="open",
                )
            )
            session.flush()
            kept, superseded = restabilize_open_returns(session, project.anomalies)
            assert superseded == 1
            assert kept == 1
            stable = session.scalars(select(MarketAnomaly).where(MarketAnomaly.status == "open")).one()
            assert stable.evidence["return"] == "100"
            quiet = session.scalars(select(MarketAnomaly).where(MarketAnomaly.status == "superseded")).one()
            assert quiet.observed_value == Decimal("-14593")
            assert quiet.evidence["return"] is not None
            transaction.rollback()
    finally:
        engine.dispose()
