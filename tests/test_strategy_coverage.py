"""The strategy decision stops at stored analytics coverage and finished buckets."""

from datetime import datetime, timedelta, timezone

from app.strategy.coverage import closed_starts, coverage_limit, next_decisions

AS_OF = datetime(2026, 11, 21, 15, 10, tzinfo=timezone.utc)


def test_a_later_analytics_checkpoint_does_not_raise_the_decision() -> None:
    assert coverage_limit(100, {"analytics_candles": 90, "analytics_flows": 80, "analytics_whales": 95}) == 80


def test_a_missing_analytics_checkpoint_is_not_a_usable_window() -> None:
    assert coverage_limit(100, {"analytics_candles": None, "analytics_flows": 100, "analytics_whales": None}) is None


def test_verified_warmup_stays_inside_the_latest_segment() -> None:
    checkpoints = {"analytics_candles": 180, "analytics_flows": 190, "analytics_whales": 170}
    assert coverage_limit(200, checkpoints, segment=(150, 200)) == 170
    older = {"analytics_candles": 40, "analytics_flows": 50, "analytics_whales": 30}
    assert coverage_limit(200, older, segment=(150, 200)) is None


def test_an_unfinished_bucket_is_excluded_and_a_hole_stays_in_the_grid() -> None:
    ten = datetime(2026, 11, 21, 15, 0, tzinfo=timezone.utc)
    five = datetime(2026, 11, 21, 15, 5, tzinfo=timezone.utc)
    current = datetime(2026, 11, 21, 15, 10, tzinfo=timezone.utc)
    later = datetime(2026, 11, 21, 15, 20, tzinfo=timezone.utc)
    assert closed_starts((ten, current), later) == (ten, five, current)
    assert closed_starts((ten, five, current), AS_OF) == (ten, five)
    assert closed_starts((current,), AS_OF) == ()


def test_the_first_pass_evaluates_the_coverage_block_only() -> None:
    assert next_decisions(watermark=None, limit_block=11, limit_time=AS_OF, blocks=(), bar_ends=(), bound=8) == (11,)


def test_a_pass_at_the_watermark_has_nothing_to_evaluate() -> None:
    assert next_decisions(watermark=11, limit_block=11, limit_time=AS_OF, blocks=((11, AS_OF),), bar_ends=(AS_OF,), bound=8) == ()


def test_pending_bars_stop_at_the_bound_and_a_gap_stops_the_batch() -> None:
    start = datetime(2026, 11, 21, 12, 0, tzinfo=timezone.utc)
    blocks = tuple((11 + offset, start + timedelta(minutes=5 * offset)) for offset in range(4))
    ends = tuple(moment for _number, moment in blocks)
    assert next_decisions(watermark=11, limit_block=14, limit_time=ends[-1], blocks=blocks, bar_ends=ends, bound=2) == (12, 13)
    later = start + timedelta(minutes=10)
    assert next_decisions(
        watermark=11,
        limit_block=20,
        limit_time=later,
        blocks=((10, start - timedelta(minutes=5)),),
        bar_ends=(start, later),
        bound=8,
    ) == ()
    assert next_decisions(watermark=11, limit_block=20, limit_time=later, blocks=(), bar_ends=(), bound=8) == ()
