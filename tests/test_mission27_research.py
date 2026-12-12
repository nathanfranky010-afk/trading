"""Research reconstruction stays NOT_EVALUATED. Placeholder hashes stay unverifiable. The write rolls back."""

from datetime import datetime, timezone

import pytest
from sqlalchemy.orm import Session

from app.backtesting.disaster import RESEARCH_VERSION, record_reconstruction
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 17, 28, tzinfo=timezone.utc)


def test_research_reconstruction_stays_unevaluated(recovery_session: Session) -> None:
    with pytest.raises(ConfigError, match="operator"):
        record_reconstruction(recovery_session, "  ", WHEN)
    row = record_reconstruction(recovery_session, "research-operator", WHEN)
    again = record_reconstruction(recovery_session, "research-operator", WHEN)
    assert again.id == row.id
    assert row.rule_version == RESEARCH_VERSION and row.state == "NOT_EVALUATED"
    assert row.code_hash_status == "unverifiable"
    assert row.signals == 1_536 and row.validated_signals == 0 and row.campaigns == 0
    assert row.reconstructed is False
    assert "no historical input was replaced" in row.evidence
    assert row.execution_enabled is False and row.result_is_performance is False
