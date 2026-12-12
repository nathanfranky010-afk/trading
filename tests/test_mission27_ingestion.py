"""Ingestion recovery stays FAIL. The missing blocks stay absent. The write rolls back."""

from datetime import datetime, timezone

import pytest
from sqlalchemy.orm import Session

from app.backtesting.disaster import INGESTION_VERSION, record_ingestion
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 17, 27, tzinfo=timezone.utc)


def test_ingestion_recovery_stays_failed(recovery_session: Session) -> None:
    with pytest.raises(ConfigError, match="operator"):
        record_ingestion(recovery_session, "  ", WHEN)
    row = record_ingestion(recovery_session, "research-operator", WHEN)
    again = record_ingestion(recovery_session, "research-operator", WHEN)
    assert again.id == row.id
    assert row.rule_version == INGESTION_VERSION and row.state == "FAIL"
    assert row.gap_after_block == 9_544_049 and row.gap_blocks == 5_301
    assert row.spec_494_blocks == 0 and row.rewind_run is False
    assert row.job_id == 109 and row.job_cursor == "9544050" and row.job_status == "paused"
    assert "rewind was not run" in row.evidence
    assert row.execution_enabled is False and row.result_is_performance is False
