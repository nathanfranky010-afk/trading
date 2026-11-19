"""SMA is the mean of finished closes. Undefined indicators stay NULL."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.analytics.indicators import ClosePoint, indicator_rows, sma, store_indicators, vwap
from app.database.models import SubnetLifecycle, TechnicalIndicator

START = datetime(2026, 11, 19, tzinfo=timezone.utc)


def _points() -> list[ClosePoint]:
    return [
        ClosePoint(1, START, 2, vwap_tao_rao=15, vwap_alpha_rao=6),
        ClosePoint(2, START + timedelta(seconds=300), 4),
        ClosePoint(3, START + timedelta(seconds=600), 6),
        ClosePoint(4, START + timedelta(seconds=900), 100, vwap_tao_rao=1, vwap_alpha_rao=1),
    ]


def test_sma_of_three_finished_closes_is_four() -> None:
    rows = indicator_rows(1, "5m", _points(), as_of_block=4, as_of_time=START + timedelta(seconds=900), sma_length=3)
    finished = [row for row in rows if row.indicator == "sma"]
    assert [row.value for row in finished] == [None, None, Decimal(4)]
    assert finished[-1].inputs_ready is True
    assert all(row.bucket_start < START + timedelta(seconds=900) for row in rows)
    vwap_row = next(row for row in rows if row.indicator == "vwap" and row.bucket_start == START)
    assert vwap_row.value == Decimal(15) / Decimal(6)
    assert vwap(15, 0) is None
    assert sma([2, 4], 3) is None
    undefined = [row for row in rows if row.indicator == "ema"]
    assert undefined
    assert all(row.value is None and row.inputs_ready is False for row in undefined)


def test_a_later_close_does_not_change_the_earlier_mean() -> None:
    early = indicator_rows(1, "5m", _points(), as_of_block=2, as_of_time=START + timedelta(seconds=600), sma_length=2)
    values = [row.value for row in early if row.indicator == "sma"]
    assert values == [None, Decimal(3)]


def test_indicator_rows_store_once() -> None:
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
                netuid=202,
                registered_at_block=1,
                mechanism=1,
                market_kind="alpha_amm",
                first_seen_block=1,
            )
            session.add(lifecycle)
            session.flush()
            rows = indicator_rows(
                lifecycle.id,
                "5m",
                _points(),
                as_of_block=4,
                as_of_time=START + timedelta(seconds=900),
                sma_length=3,
            )
            store_indicators(session, rows)
            store_indicators(session, rows)
            session.flush()
            count = session.scalar(
                select(func.count())
                .select_from(TechnicalIndicator)
                .where(TechnicalIndicator.lifecycle_id == lifecycle.id)
            )
            assert count == len(rows)
            transaction.rollback()
    finally:
        engine.dispose()
