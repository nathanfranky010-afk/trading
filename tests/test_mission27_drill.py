"""The drill stays not_run. No fault is injected. The write rolls back."""

from datetime import datetime, timezone

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.backtesting.disaster import DRILL_VERSION, record_drill
from app.core.errors import ConfigError
from app.database.models import CollectionCheckpoint

WHEN = datetime(2026, 11, 23, 17, 33, tzinfo=timezone.utc)


def test_the_drill_stays_unrun(recovery_session: Session) -> None:
    checkpoints = recovery_session.scalar(select(func.count()).select_from(CollectionCheckpoint))
    with pytest.raises(ConfigError, match="operator"):
        record_drill(recovery_session, "  ", WHEN)
    row = record_drill(recovery_session, "research-operator", WHEN)
    again = record_drill(recovery_session, "research-operator", WHEN)
    assert again.id == row.id
    assert row.rule_version == DRILL_VERSION and row.state == "not_run"
    assert row.drill_executed is False and row.fault_injected is False and row.worker_stopped is False
    assert row.checkpoint_count == checkpoints
    assert row.job_id == 109 and row.job_cursor == "9544050" and row.job_status == "paused"
    assert "no drill was executed" in row.evidence
    assert row.execution_enabled is False and row.result_is_performance is False
