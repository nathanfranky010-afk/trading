"""Incremental indicators match the full-history pass on finite windows and stay close on recursive ones."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import delete, insert, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.analytics.indicators.compute import (
    ClosePoint,
    indicator_rows,
    publish_spot_indicators,
    store_indicators,
    store_indicators_batch,
)
from app.config.loader import load_config, project_root
from app.core.errors import ConfigError
from app.database.models import Base, Block, MarketCandle, SubnetLifecycle, TechnicalIndicator
from tests.isolation import isolated_schemas

START = datetime(2026, 11, 25, tzinfo=timezone.utc)
BAR = timedelta(minutes=5)
MISSING_ENV = Path("/tmp/btis-no-such-env-file")
FINITE = {"sma", "vwap", "bollinger_mid", "bollinger_upper", "bollinger_lower"}
RECURSIVE = {"ema", "rsi", "macd", "macd_signal", "macd_histogram", "atr"}
FORMULA = {
    "sma_length": 20,
    "ema_lengths": (12, 26, 50),
    "rsi_length": 14,
    "macd_fast": 12,
    "macd_slow": 26,
    "macd_signal": 9,
    "bollinger_length": 20,
    "bollinger_stdev": Decimal(2),
    "atr_length": 14,
}
PUBLISH = {
    "sma_length": 20,
    "ema_lengths": [12, 26, 50],
    "rsi_length": 14,
    "macd_fast": 12,
    "macd_slow": 26,
    "macd_signal": 9,
    "bollinger_length": 20,
    "bollinger_stdev": Decimal(2),
    "atr_length": 14,
}


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def _partitions(connection, schema: str) -> None:
    for table in ("market_candles", "technical_indicators"):
        partitioned = connection.exec_driver_sql(
            "SELECT relkind = 'p' FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            f"WHERE n.nspname = '{schema}' AND c.relname = '{table}'"
        ).scalar()
        if partitioned:
            connection.exec_driver_sql(
                f"CREATE TABLE {schema}.{table}_default PARTITION OF {schema}.{table} DEFAULT"
            )


def _price(seed: int, index: int) -> int:
    value = 8_000_000 + seed * 10_000 + ((index * 1103515245 + 12345 + seed) % 4001) - 2000
    return max(value, 1_000)


def _points(bars: int, *, seed: int = 1, gap_at: int | None = None, null_at: int | None = None) -> list[ClosePoint]:
    points: list[ClosePoint] = []
    block = 1
    for index in range(bars):
        if gap_at is not None and index == gap_at:
            continue
        close = None if null_at is not None and index == null_at else _price(seed, index)
        high = None if close is None else close + 40 + (index % 11)
        low = None if close is None else max(close - 35 - (index % 7), 1)
        points.append(ClosePoint(block, START + BAR * index, close, high_rao=high, low_rao=low))
        block += 1
    return points


def _row_key(row: TechnicalIndicator) -> tuple:
    return (row.lifecycle_id, row.interval, row.bucket_start, row.indicator, row.parameter_set)


def _index(rows: list[TechnicalIndicator]) -> dict[tuple, TechnicalIndicator]:
    return {_row_key(row): row for row in rows}


def _errors(full: dict[tuple, TechnicalIndicator], incremental: dict[tuple, TechnicalIndicator]) -> dict[str, Decimal]:
    assert set(full) == set(incremental)
    finite_mismatch = 0
    max_abs = Decimal(0)
    max_rel = Decimal(0)
    none_mismatch = 0
    for key, left in full.items():
        right = incremental[key]
        if left.inputs_ready != right.inputs_ready or left.as_of_block != right.as_of_block:
            finite_mismatch += 1
        if left.value is None or right.value is None:
            if left.value != right.value:
                none_mismatch += 1
            continue
        delta = abs(left.value - right.value)
        rel = delta / abs(left.value) if left.value != 0 else delta
        if left.indicator in FINITE:
            if left.value != right.value:
                finite_mismatch += 1
        else:
            if delta > max_abs:
                max_abs = delta
            if rel > max_rel:
                max_rel = rel
    return {
        "finite_mismatch": Decimal(finite_mismatch),
        "none_mismatch": Decimal(none_mismatch),
        "max_abs": max_abs,
        "max_rel": max_rel,
    }


def _emit_window(points: list[ClosePoint], *, warmup_bars: int, new_bars: int, lifecycle_id: int = 1) -> tuple[list, list]:
    as_of_time = points[-1].block_time + BAR
    as_of_block = points[-1].block_number
    full = indicator_rows(
        lifecycle_id,
        "5m",
        points,
        as_of_block=as_of_block,
        as_of_time=as_of_time,
        **FORMULA,
    )
    previous_time = as_of_time - BAR * new_bars
    emitted = [row for row in full if row.bucket_start + BAR > previous_time]
    window = points[-(warmup_bars + new_bars) :]
    incremental = indicator_rows(
        lifecycle_id,
        "5m",
        window,
        as_of_block=as_of_block,
        as_of_time=as_of_time,
        emit_after=previous_time,
        **FORMULA,
    )
    return emitted, incremental


def test_incremental_flag_defaults_off_and_reads_the_environment() -> None:
    settings = load_config(
        project_root() / "config" / "base.yaml",
        require_database=False,
        environ={},
        env_file=MISSING_ENV,
    )
    assert settings.btas.indicators is not None
    assert settings.btas.indicators.incremental is False
    assert settings.btas.indicators.warmup_bars == 500
    enabled = load_config(
        project_root() / "config" / "base.yaml",
        require_database=False,
        environ={"BTIS_INDICATORS_INCREMENTAL": "true", "BTIS_INDICATORS_WARMUP_BARS": "800"},
        env_file=MISSING_ENV,
    )
    assert enabled.btas.indicators is not None
    assert enabled.btas.indicators.incremental is True
    assert enabled.btas.indicators.warmup_bars == 800
    with pytest.raises(ConfigError, match="BTIS_INDICATORS_INCREMENTAL"):
        load_config(
            project_root() / "config" / "base.yaml",
            require_database=False,
            environ={"BTIS_INDICATORS_INCREMENTAL": "maybe"},
            env_file=MISSING_ENV,
        )
    with pytest.raises(ConfigError, match="warmup_bars"):
        load_config(
            project_root() / "config" / "base.yaml",
            require_database=False,
            environ={"BTIS_INDICATORS_WARMUP_BARS": "10"},
            env_file=MISSING_ENV,
        )


def test_emit_after_builds_rows_only_for_newly_closed_bars() -> None:
    points = _points(40)
    as_of_time = points[-1].block_time + BAR
    previous_time = as_of_time - BAR
    full = indicator_rows(1, "5m", points, as_of_block=40, as_of_time=as_of_time, **FORMULA)
    kept = [row for row in full if row.bucket_start + BAR > previous_time]
    emitted = indicator_rows(
        1, "5m", points, as_of_block=40, as_of_time=as_of_time, emit_after=previous_time, **FORMULA
    )
    assert [_row_key(row) for row in emitted] == [_row_key(row) for row in kept]
    assert [row.value for row in emitted] == [row.value for row in kept]
    assert {row.indicator for row in emitted} == FINITE | RECURSIVE
    assert len(emitted) == 13


def test_short_history_and_one_bar_pass_match_exactly() -> None:
    points = _points(30)
    emitted, incremental = _emit_window(points, warmup_bars=500, new_bars=1)
    stats = _errors(_index(emitted), _index(incremental))
    assert stats["finite_mismatch"] == 0
    assert stats["none_mismatch"] == 0
    assert stats["max_abs"] == 0
    assert stats["max_rel"] == 0


def test_gap_and_null_resets_inside_the_warmup_match_exactly() -> None:
    points = _points(80, gap_at=50, null_at=60)
    emitted, incremental = _emit_window(points, warmup_bars=500, new_bars=3)
    stats = _errors(_index(emitted), _index(incremental))
    assert stats["finite_mismatch"] == 0
    assert stats["none_mismatch"] == 0
    assert stats["max_abs"] == 0


@pytest.mark.parametrize("new_bars", [1, 4])
def test_thousand_bar_series_finite_windows_are_exact_and_recursive_error_is_tiny(new_bars: int) -> None:
    reports = []
    for lifecycle_id, seed in ((1, 1), (2, 7), (3, 19)):
        gap_at = 1100 if seed == 7 else None
        points = _points(1200, seed=seed, gap_at=gap_at)
        emitted, incremental = _emit_window(
            points, warmup_bars=500, new_bars=new_bars, lifecycle_id=lifecycle_id
        )
        stats = _errors(_index(emitted), _index(incremental))
        reports.append((lifecycle_id, stats))
        assert stats["finite_mismatch"] == 0, (lifecycle_id, stats)
        assert stats["none_mismatch"] == 0, (lifecycle_id, stats)
        if gap_at is not None:
            assert stats["max_abs"] == 0, (lifecycle_id, stats)
        else:
            assert stats["max_rel"] < Decimal("1e-12"), (lifecycle_id, stats)
    worst_abs = max(item[1]["max_abs"] for item in reports)
    worst_rel = max(item[1]["max_rel"] for item in reports)
    assert worst_abs >= 0
    assert worst_rel < Decimal("1e-12")


def _seed_market(session: Session, *, bars: int, subnets: int = 3) -> tuple[list[int], int, int]:
    lives = []
    for netuid in range(1, subnets + 1):
        life = SubnetLifecycle(
            netuid=netuid,
            registered_at_block=1,
            mechanism=1,
            market_kind="alpha_amm",
            first_seen_block=1,
        )
        session.add(life)
        lives.append(life)
    root = SubnetLifecycle(
        netuid=0,
        registered_at_block=1,
        mechanism=1,
        market_kind="root",
        first_seen_block=1,
    )
    session.add(root)
    session.flush()
    block_rows = []
    candle_rows = []
    for index in range(bars):
        start = START + BAR * index
        number = index + 1
        block_rows.append(
            dict(
                block_number=number,
                block_hash=f"inc-{number}",
                block_time=start + timedelta(seconds=12),
                source="live",
            )
        )
        for life in lives:
            close = _price(life.netuid, index)
            if life.netuid == 2 and index == 40:
                continue
            missing = life.netuid == 3 and index == 55
            candle_rows.append(
                dict(
                    candle_basis="spot_state",
                    interval="5m",
                    bucket_start=start,
                    lifecycle_id=life.id,
                    open_price_rao=None if missing else Decimal(close),
                    high_price_rao=None if missing else Decimal(close + 25),
                    low_price_rao=None if missing else Decimal(close - 20),
                    close_price_rao=None if missing else Decimal(close),
                )
            )
        candle_rows.append(
            dict(
                candle_basis="spot_state",
                interval="5m",
                bucket_start=start,
                lifecycle_id=root.id,
                close_price_rao=Decimal(1),
                high_price_rao=Decimal(1),
                low_price_rao=Decimal(1),
            )
        )
    end_number = bars + 1
    previous_number = bars + 2
    block_rows.append(
        dict(
            block_number=end_number,
            block_hash=f"inc-{end_number}",
            block_time=START + BAR * bars,
            source="live",
        )
    )
    session.execute(insert(Block), block_rows)
    session.execute(insert(MarketCandle), candle_rows)
    session.flush()
    return [life.id for life in lives], end_number, previous_number


def _published(session: Session) -> dict[tuple, tuple]:
    rows = session.scalars(select(TechnicalIndicator)).all()
    return {
        (row.lifecycle_id, row.interval, row.bucket_start, row.indicator, row.parameter_set): (
            row.value,
            row.inputs_ready,
            row.as_of_block,
            row.method_version,
        )
        for row in rows
    }


def _publish(session: Session, *, end: int, previous: int | None, incremental: bool) -> int:
    return publish_spot_indicators(
        session,
        version="btas-indicators-v1",
        interval="5m",
        end=end,
        previous=previous,
        incremental=incremental,
        warmup_bars=500,
        **PUBLISH,
    )


@pytest.mark.parametrize("new_bars", [1, 5])
def test_publish_incremental_matches_full_history_on_short_and_gapped_series(new_bars: int) -> None:
    with isolated_schemas(_url(), [Base.metadata]) as (engine, schemas):
        with engine.begin() as connection:
            _partitions(connection, schemas["btis"])
        with Session(engine) as session:
            ids, end, _unused = _seed_market(session, bars=80)
            previous_time = START + BAR * (80 - new_bars)
            previous = 10_000
            session.add(
                Block(
                    block_number=previous,
                    block_hash="inc-prev",
                    block_time=previous_time,
                    source="live",
                )
            )
            session.flush()
            full_count = _publish(session, end=end, previous=previous, incremental=False)
            full_rows = _published(session)
            session.execute(delete(TechnicalIndicator))
            session.flush()
            inc_count = _publish(session, end=end, previous=previous, incremental=True)
            inc_rows = _published(session)
            assert full_count == inc_count
            assert set(full_rows) == set(inc_rows)
            finite_mismatch = 0
            max_abs = Decimal(0)
            for key, left in full_rows.items():
                right = inc_rows[key]
                assert left[1:] == right[1:]
                if left[0] is None or right[0] is None:
                    assert left[0] == right[0]
                    continue
                indicator = key[3]
                if indicator in FINITE:
                    if left[0] != right[0]:
                        finite_mismatch += 1
                else:
                    delta = abs(left[0] - right[0])
                    if delta > max_abs:
                        max_abs = delta
            assert finite_mismatch == 0
            assert max_abs == 0
            assert all(key[0] in ids for key in full_rows)
            session.rollback()


def test_publish_cold_start_with_the_flag_on_writes_the_full_history() -> None:
    with isolated_schemas(_url(), [Base.metadata]) as (engine, schemas):
        with engine.begin() as connection:
            _partitions(connection, schemas["btis"])
        with Session(engine) as session:
            _ids, end, _unused = _seed_market(session, bars=25, subnets=2)
            full_count = _publish(session, end=end, previous=None, incremental=False)
            full_rows = _published(session)
            session.execute(delete(TechnicalIndicator))
            session.flush()
            inc_count = _publish(session, end=end, previous=None, incremental=True)
            assert inc_count == full_count
            assert _published(session) == full_rows
            session.rollback()


def test_publish_long_series_reports_recursive_error_and_zero_finite_diff() -> None:
    with isolated_schemas(_url(), [Base.metadata]) as (engine, schemas):
        with engine.begin() as connection:
            _partitions(connection, schemas["btis"])
        with Session(engine) as session:
            ids, end, _unused = _seed_market(session, bars=1100, subnets=3)
            previous = 20_000
            session.add(
                Block(
                    block_number=previous,
                    block_hash="inc-prev-long",
                    block_time=START + BAR * 1099,
                    source="live",
                )
            )
            session.flush()
            _publish(session, end=end, previous=previous, incremental=False)
            full_rows = _published(session)
            session.execute(delete(TechnicalIndicator))
            session.flush()
            _publish(session, end=end, previous=previous, incremental=True)
            inc_rows = _published(session)
            assert set(full_rows) == set(inc_rows)
            finite_mismatch = 0
            none_mismatch = 0
            max_abs = Decimal(0)
            max_rel = Decimal(0)
            for key, left in full_rows.items():
                right = inc_rows[key]
                if left[0] is None or right[0] is None:
                    if left[0] != right[0]:
                        none_mismatch += 1
                    continue
                if key[3] in FINITE:
                    if left[0] != right[0]:
                        finite_mismatch += 1
                    continue
                delta = abs(left[0] - right[0])
                rel = delta / abs(left[0]) if left[0] != 0 else delta
                if delta > max_abs:
                    max_abs = delta
                if rel > max_rel:
                    max_rel = rel
            assert finite_mismatch == 0
            assert none_mismatch == 0
            # Subnet 2 has a gap at bar 40, outside the 500-bar window, so recursive
            # values reconverge; subnet 3 has a NULL close at bar 55, also outside.
            assert max_rel < Decimal("1e-12")
            assert all(key[0] in ids for key in full_rows)
            session.rollback()


def test_batch_store_matches_row_lookup_store() -> None:
    with isolated_schemas(_url(), [Base.metadata]) as (engine, schemas):
        with engine.begin() as connection:
            _partitions(connection, schemas["btis"])
        with Session(engine) as session:
            life = SubnetLifecycle(
                netuid=9,
                registered_at_block=1,
                mechanism=1,
                market_kind="alpha_amm",
                first_seen_block=1,
            )
            session.add(life)
            session.flush()
            rows = indicator_rows(
                life.id,
                "5m",
                _points(30),
                as_of_block=30,
                as_of_time=START + BAR * 30,
                **FORMULA,
            )
            store_indicators(session, rows)
            session.flush()
            first = _published(session)
            changed = indicator_rows(
                life.id,
                "5m",
                _points(30, seed=4),
                as_of_block=30,
                as_of_time=START + BAR * 30,
                **FORMULA,
            )
            store_indicators_batch(session, changed)
            store_indicators_batch(session, changed)
            session.flush()
            second = _published(session)
            assert len(second) == len(first)
            assert any(second[key][0] != first[key][0] for key in first if first[key][0] is not None)
            session.rollback()
