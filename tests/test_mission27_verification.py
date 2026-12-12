"""Verification stays NOT_EVALUATED. The gap and the absent backup block certification. The write rolls back."""

from datetime import datetime, timezone

import pytest
from sqlalchemy.orm import Session

from app.backtesting.disaster import VERIFICATION_VERSION, record_verification
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 17, 32, tzinfo=timezone.utc)


def test_verification_stays_unevaluated(recovery_session: Session) -> None:
    with pytest.raises(ConfigError, match="operator"):
        record_verification(recovery_session, "  ", WHEN)
    row = record_verification(recovery_session, "research-operator", WHEN)
    again = record_verification(recovery_session, "research-operator", WHEN)
    assert again.id == row.id
    assert row.rule_version == VERIFICATION_VERSION and row.state == "NOT_EVALUATED"
    assert row.certified is False
    assert row.backup_state == "unverified" and row.ingestion_state == "FAIL"
    assert "certification stays false" in row.evidence
    assert row.execution_enabled is False and row.result_is_performance is False
