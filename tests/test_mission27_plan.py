"""Recovery orchestration stays unauthorized. No stage is executed. The write rolls back."""

from datetime import datetime, timezone

import pytest
from sqlalchemy.orm import Session

from app.backtesting.disaster import PLAN_VERSION, record_plan
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 17, 31, tzinfo=timezone.utc)


def test_recovery_orchestration_stays_unauthorized(recovery_session: Session) -> None:
    with pytest.raises(ConfigError, match="operator"):
        record_plan(recovery_session, "  ", WHEN)
    row = record_plan(recovery_session, "research-operator", WHEN)
    again = record_plan(recovery_session, "research-operator", WHEN)
    assert again.id == row.id
    assert row.rule_version == PLAN_VERSION and row.state == "not_authorized"
    assert row.stage_executed is False
    assert row.job_id == 109 and row.job_cursor == "9544050" and row.job_status == "paused"
    assert "no stage was executed" in row.evidence
    assert row.execution_enabled is False and row.result_is_performance is False
