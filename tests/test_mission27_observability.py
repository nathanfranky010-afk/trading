"""Recovery observability stays unknown. Missing telemetry is not success. The write rolls back."""

from datetime import datetime, timezone

import pytest
from sqlalchemy.orm import Session

from app.backtesting.disaster import OBSERVATION_VERSION, record_recovery_observability
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 17, 35, tzinfo=timezone.utc)


def test_recovery_observability_stays_unknown(recovery_session: Session) -> None:
    with pytest.raises(ConfigError, match="operator"):
        record_recovery_observability(recovery_session, "  ", WHEN)
    row = record_recovery_observability(recovery_session, "research-operator", WHEN)
    again = record_recovery_observability(recovery_session, "research-operator", WHEN)
    assert again.id == row.id
    assert row.rule_version == OBSERVATION_VERSION and row.state == "unknown"
    assert row.telemetry_rows == 0 and row.trace_ids == 0
    assert row.rpo is None and row.rto is None
    assert "missing telemetry is not a successful restore" in row.evidence
    assert row.execution_enabled is False and row.result_is_performance is False
