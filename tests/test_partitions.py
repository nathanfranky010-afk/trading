from datetime import date

import pytest

from app.database.partitions import (
    block_partition_bounds,
    upcoming_block_starts,
    upcoming_month_starts,
)


def test_block_ranges_are_one_million_wide() -> None:
    assert block_partition_bounds(0) == (0, 1_000_000)
    assert block_partition_bounds(9_541_273) == (9_000_000, 10_000_000)
    assert block_partition_bounds(10_000_000) == (10_000_000, 11_000_000)


def test_upcoming_ranges_cover_the_anchor_and_two_ahead() -> None:
    assert upcoming_block_starts(9_541_273) == [9_000_000, 10_000_000, 11_000_000]


def test_upcoming_months_cover_the_anchor_and_two_ahead() -> None:
    assert upcoming_month_starts(date(2026, 11, 19)) == [
        date(2026, 11, 1),
        date(2026, 12, 1),
        date(2027, 1, 1),
    ]


def test_negative_block_is_rejected() -> None:
    with pytest.raises(ValueError):
        block_partition_bounds(-1)
