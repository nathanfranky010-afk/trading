"""A dataset range has to be two block numbers. None is not ordered against an int."""

from datetime import datetime, timezone

import pytest

from app.backtesting.dataset import Request, build
from app.core.errors import ConfigError


def test_a_missing_block_is_a_range_error() -> None:
    with pytest.raises(ConfigError, match="range"):
        build(None, Request(None, 1), datetime.now(timezone.utc))
