"""Governance recovery stays unauthorized. No authority is revived. The write rolls back."""

from datetime import datetime, timezone

import pytest
from sqlalchemy.orm import Session

from app.backtesting.disaster import GOVERNANCE_VERSION, record_authority
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 17, 30, tzinfo=timezone.utc)


def test_governance_recovery_stays_unauthorized(recovery_session: Session) -> None:
    with pytest.raises(ConfigError, match="operator"):
        record_authority(recovery_session, "  ", WHEN)
    row = record_authority(recovery_session, "research-operator", WHEN)
    again = record_authority(recovery_session, "research-operator", WHEN)
    assert again.id == row.id
    assert row.rule_version == GOVERNANCE_VERSION and row.state == "not_authorized"
    assert row.authority_revived is False and row.certifications == 0 and row.governance_present is False
    assert "no authority was revived" in row.evidence
    assert row.execution_enabled is False and row.result_is_performance is False
