"""Recovery security stays refused. A clear scan grants no restore right. The write rolls back."""

from datetime import datetime, timezone

import pytest
from sqlalchemy.orm import Session

from app.backtesting.disaster import SECURITY_VERSION, record_recovery_security
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 17, 37, tzinfo=timezone.utc)


def test_recovery_security_stays_refused(recovery_session: Session) -> None:
    with pytest.raises(ConfigError, match="operator"):
        record_recovery_security(recovery_session, "  ", WHEN)
    row = record_recovery_security(recovery_session, "research-operator", WHEN)
    again = record_recovery_security(recovery_session, "research-operator", WHEN)
    assert again.id == row.id
    assert row.rule_version == SECURITY_VERSION and row.state == "refused"
    assert row.restore_granted is False and row.isolation_clear is True
    assert "no restore right was granted" in row.evidence and "://" not in row.evidence
    assert row.execution_enabled is False and row.result_is_performance is False
