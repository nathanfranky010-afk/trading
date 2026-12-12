"""Backup integrity stays unverified. No dump is taken. The write rolls back."""

from datetime import datetime, timezone

import pytest
from sqlalchemy.orm import Session

from app.backtesting.disaster import BACKUP_VERSION, record_backup
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 17, 26, tzinfo=timezone.utc)


def test_backup_integrity_stays_unverified(recovery_session: Session) -> None:
    with pytest.raises(ConfigError, match="operator"):
        record_backup(recovery_session, "  ", WHEN)
    row = record_backup(recovery_session, "research-operator", WHEN)
    again = record_backup(recovery_session, "research-operator", WHEN)
    assert again.id == row.id
    assert row.rule_version == BACKUP_VERSION and row.state == "unverified"
    assert row.manifests == 0 and row.archived_wal == 0
    assert row.archive_mode == "off" and row.data_checksums is False
    assert "no dump was taken" in row.evidence
    assert row.execution_enabled is False and row.result_is_performance is False
