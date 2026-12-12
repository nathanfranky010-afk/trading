"""Continuity stays unauthorized. No service is resumed. The write rolls back."""

from datetime import datetime, timezone

import pytest
from sqlalchemy.orm import Session

from app.backtesting.disaster import CONTINUITY_VERSION, record_continuity
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 17, 34, tzinfo=timezone.utc)


def test_continuity_stays_unauthorized(recovery_session: Session) -> None:
    with pytest.raises(ConfigError, match="operator"):
        record_continuity(recovery_session, "  ", WHEN)
    row = record_continuity(recovery_session, "research-operator", WHEN)
    again = record_continuity(recovery_session, "research-operator", WHEN)
    assert again.id == row.id
    assert row.rule_version == CONTINUITY_VERSION and row.state == "not_authorized"
    assert row.resumed is False
    assert "no service was resumed" in row.evidence
    assert row.execution_enabled is False and row.result_is_performance is False
